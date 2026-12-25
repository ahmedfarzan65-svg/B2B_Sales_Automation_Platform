"""Create clearly synthetic demo data in a user's first workspace.

    python manage.py seed_demo you@example.com
    python manage.py seed_demo demo@prospectflow.test --create-login

--create-login makes a verified local account and workspace if missing and writes
its random password to backend/var/demo-login.txt (gitignored).
"""
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts import services as accounts
from apps.companies import services as companies
from apps.contacts import services as contacts
from apps.icp import services as icps
from apps.leads import services as leads
from apps.lists import services as lists
from apps.tenancy.services import create_workspace, workspaces_for
from shared.db import workspace_context

MARK = "Synthetic demo record."
COMPANIES = [
    ("Northwind Ledger", "Financial Services", 220, "United Kingdom", "Payments reconciliation and compliance API."),
    ("Cobalt Harbor", "Logistics", 640, "Germany", "Freight visibility for warehouse and fleet teams."),
    ("Juniper Clinic Systems", "Healthcare", 90, "United States", "Patient scheduling software for clinics."),
    ("Saffron Cloudworks", "Software", 140, "Pakistan", "SaaS workflow automation with a developer API."),
    ("Meridian Fabrication", "Manufacturing", 1200, "United States", "Industrial machinery and fabrication."),
    ("Tidewater Lending", "Financial Services", 75, "United States", "Digital lending for small businesses."),
    ("Orchard Retail Group", "E-commerce and Retail", 310, "Netherlands", "Online store operator using Shopify."),
    ("Ironwood Security", "Cybersecurity", 55, "United Kingdom", "Threat detection for mid-market IT teams."),
    ("Lantern Learning", "Education", 40, "Canada", "E-learning platform for universities."),
    ("Basalt Energy", "Energy", 480, "United Arab Emirates", "Solar installation and utility services."),
]
PEOPLE = [("Amna", "Siddiqui", "VP Sales"), ("Daniel", "Okafor", "Chief Technology Officer"),
          ("Lena", "Hoffmann", "Head of Operations"), ("Omar", "Haddad", "Finance Director")]


class Command(BaseCommand):
    help = "Seed synthetic companies, contacts, leads, an ICP and a list."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--create-login", action="store_true")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        if options["create_login"]:
            self._create_login(email)
        user = get_user_model().objects.filter(email=email).first()
        if user is None:
            raise CommandError("No user with that email address.")
        membership = workspaces_for(user).order_by("created_at").first()
        if membership is None:
            raise CommandError("That user has no workspace yet.")
        ws = membership.workspace
        with transaction.atomic(), workspace_context(ws.id):
            counts = self._seed(ws, user)
        self.stdout.write(self.style.SUCCESS(f"Seeded workspace '{ws.name}': {counts}"))

    def _create_login(self, email):
        users = get_user_model().objects
        if users.filter(email=email).exists():
            return
        password = secrets.token_urlsafe(15)
        accounts.register(email, password, "Demo Owner")
        user = users.get(email=email)
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
        create_workspace(user, name="Demo Workspace")
        path = settings.BASE_DIR / "var" / "demo-login.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"email: {email}\npassword: {password}\n", encoding="utf-8")
        self.stdout.write(f"Login written to {path}")

    def _seed(self, ws, user):
        icp = next((i for i in icps.list_icps(ws) if i["name"] == "Demo: mid-market software and fintech"), None)
        if icp is None:
            obj = icps.create(ws, user, name="Demo: mid-market software and fintech", description=MARK, attributes={
                "industries": ["Software", "Financial Services"], "employee_min": 50, "employee_max": 500,
                "geographies": ["United States", "Europe"], "job_titles": ["VP Sales", "Chief Technology Officer"],
                "keywords": ["payments", "compliance", "api"]})
            icps.update(ws, obj, user, status="active")
            version = icps.current_version(ws, obj)
        else:
            version = icps.require_version(ws, icp["current_version_id"])
        lead_ids, new_contacts = [], 0
        for index, (name, industry, size, geography, about) in enumerate(COMPANIES):
            domain = f"{name.lower().replace(' ', '-')}.example"
            company, _ = companies.upsert(ws, {
                "name": f"{name} (demo)", "domain": domain, "industry": industry, "employee_count": size,
                "geography": geography, "description": f"{about} {MARK}"}, provider="demo_seed")
            for offset in range(2):
                first, last, title = PEOPLE[(index + offset) % len(PEOPLE)]
                contact, created = contacts.upsert(ws, {
                    "first_name": first, "last_name": last, "job_title": title,
                    "email": f"{first}.{last}@{domain}".lower(), "lawful_basis": "legitimate_interest",
                    "consent_source": MARK}, company=company, provider="demo_seed")
                new_contacts += created
                if created:
                    contacts.set_email_status(ws, contact, "valid", provider="demo_seed", detail="sandbox domain")
                lead, _ = leads.create(ws, contact=contact, icp_version=version, source="demo", actor=user)
                lead_ids.append(lead.id)
        icps.score(ws, version, actor=user)
        demo_list = lists.get_or_create_static(ws, "Demo: first outreach", actor=user)
        lists.add_leads(ws, demo_list, lead_ids)
        return f"{len(COMPANIES)} companies, {new_contacts} new contacts, {len(lead_ids)} leads in the demo list"
