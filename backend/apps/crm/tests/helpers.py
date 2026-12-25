def make_company(actor, name="Acme"):
    from apps.companies.services import upsert
    with actor.ctx():
        return upsert(actor.workspace, {"name": name})[0]


def make_contact(actor, company=None, email="pat@acme.test"):
    from apps.contacts.services import upsert
    with actor.ctx():
        return upsert(actor.workspace, {"first_name": "Pat", "email": email}, company=company)[0]
