"""Safe expression evaluator for formula columns (S1). Walks a whitelisted syntax tree; never uses eval."""
import ast
import operator

from shared.errors import Invalid

MAX_SOURCE, MAX_NODES, MAX_TEXT, MAX_NUMBER = 500, 120, 2000, 10 ** 15


class FormulaError(ValueError):
    pass


def _text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _bounded(value):
    if isinstance(value, str) and len(value) > MAX_TEXT:
        raise FormulaError("Result is too long.")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and not -MAX_NUMBER <= value <= MAX_NUMBER:
        raise FormulaError("Number is out of range.")
    return value


def _number(value):
    if isinstance(value, bool) or value in (None, ""):
        return int(bool(value))
    if isinstance(value, (int, float)):
        return value
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        raise FormulaError(f"'{str(value)[:30]}' is not a number.")
    return int(number) if number.is_integer() else number


def _split(value, separator, index=0):
    parts = _text(value).split(_text(separator) or None)
    i = int(_number(index))
    return parts[i] if -len(parts) <= i < len(parts) else ""


FUNCTIONS = {
    "concat": lambda *a: "".join(map(_text, a)),
    "upper": lambda v: _text(v).upper(),
    "lower": lambda v: _text(v).lower(),
    "title": lambda v: _text(v).title(),
    "trim": lambda v: _text(v).strip(),
    "len": lambda v: len(_text(v)),
    "contains": lambda v, part: _text(part).lower() in _text(v).lower(),
    "replace": lambda v, old, new: _text(v).replace(_text(old), _text(new)) if _text(old) else _text(v),
    "split": _split,
    "left": lambda v, n: _text(v)[:max(int(_number(n)), 0)],
    "right": lambda v, n: _text(v)[-int(_number(n)):] if _number(n) > 0 else "",
    "number": _number,
    "text": _text,
    "round": lambda v, n=0: round(_number(v), min(max(int(_number(n)), 0), 6)),
    "min": lambda *a: min(map(_number, a)),
    "max": lambda *a: max(map(_number, a)),
    "coalesce": lambda *a: next((x for x in a if x not in (None, "")), ""),
    "if_": lambda cond, yes, no="": yes if cond else no,
}
_ARITHMETIC = {ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod}
_COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
            ast.Gt: operator.gt, ast.GtE: operator.ge}
_ALLOWED = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
            ast.IfExp, ast.Call, ast.List, ast.Tuple, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.USub,
            ast.Not, ast.And, ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn)


def compile_formula(source, names=None):
    """Parse and validate. Raises Invalid with a message a user can act on."""
    def bad(message):
        return Invalid(message, fields={"expression": [message]})
    if not isinstance(source, str) or not source.strip():
        raise bad("Write a formula.")
    if len(source) > MAX_SOURCE:
        raise bad("The formula is too long.")
    try:
        tree = ast.parse(source.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise bad("The formula has a syntax error.")
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES:
        raise bad("The formula is too complex.")
    calls = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    for node in nodes:
        if not isinstance(node, _ALLOWED):
            raise bad(f"{type(node).__name__} is not allowed in formulas.")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords:
                raise bad("Only the listed functions can be called.")
        if isinstance(node, ast.Name) and id(node) not in calls and names is not None and node.id not in names:
            raise bad(f"Unknown field '{node.id}'.")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (str, int, float, bool, type(None))):
            raise bad("Unsupported value.")
    return tree


def _eval(node, context):
    if isinstance(node, ast.Constant):
        return _bounded(node.value)
    if isinstance(node, ast.Name):
        return context.get(node.id, "")
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval(n, context) for n in node.elts]
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, context)
        return (not value) if isinstance(node.op, ast.Not) else -_number(value)
    if isinstance(node, ast.BoolOp):
        value = None
        for child in node.values:
            value = _eval(child, context)
            if bool(value) != isinstance(node.op, ast.And):
                return value
        return value
    if isinstance(node, ast.IfExp):
        return _eval(node.body if _eval(node.test, context) else node.orelse, context)
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, context), _eval(node.right, context)
        if isinstance(node.op, ast.Add):
            if isinstance(left, str) or isinstance(right, str):
                return _bounded(_text(left) + _text(right))
            return _bounded(_number(left) + _number(right))
        try:
            return _bounded(_ARITHMETIC[type(node.op)](_number(left), _number(right)))
        except ZeroDivisionError:
            raise FormulaError("Division by zero.")
    if isinstance(node, ast.Compare):
        left = _eval(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, context)
            if isinstance(op, (ast.In, ast.NotIn)):
                found = left in right if isinstance(right, list) else _text(left) in _text(right)
                ok = found if isinstance(op, ast.In) else not found
            else:
                if isinstance(left, (int, float)) != isinstance(right, (int, float)):
                    left, right = _number(left), _number(right)
                try:
                    ok = _COMPARE[type(op)](left, right)
                except TypeError:
                    raise FormulaError("Those values cannot be compared.")
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        try:
            return _bounded(FUNCTIONS[node.func.id](*[_eval(a, context) for a in node.args]))
        except (TypeError, IndexError, OverflowError):
            raise FormulaError(f"Check the arguments of {node.func.id}().")
    raise FormulaError("Unsupported expression.")


def evaluate(source, context):
    return _eval(compile_formula(source).body, context)
