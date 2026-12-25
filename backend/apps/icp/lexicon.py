"""Versioned vocabulary for the deterministic (local) ICP drafter and rule scorer (FR-ICP-02, FR-ICP-07)."""

VERSION = "local-rules-v1"

# industry -> (evidence terms, typical buyer titles)
INDUSTRIES = {
    "Financial Services": ("fintech|finance|financial|banking|bank|banks|lender|lending|payments|insurance|insurer|"
                           "insurtech|wealth|capital markets|credit union",
                           "Chief Financial Officer|VP Finance|Head of Risk|Head of Compliance"),
    "Healthcare": ("healthcare|health care|hospital|hospitals|clinic|clinics|medical|patient|patients|pharma|"
                   "pharmaceutical|biotech|healthtech|clinical",
                   "Chief Medical Officer|Director of Operations|Head of Clinical Operations|IT Director"),
    "Software": ("saas|software|developer|developers|devops|cloud platform|api platform|software companies|"
                 "tech companies|technology companies",
                 "Chief Technology Officer|VP Engineering|Head of Product|VP Sales"),
    "E-commerce and Retail": ("ecommerce|e-commerce|retail|retailer|retailers|online store|merchant|merchants|"
                              "shopify|marketplace|consumer brands",
                              "Head of E-commerce|Marketing Director|VP Operations|Chief Marketing Officer"),
    "Manufacturing": ("manufacturing|manufacturer|manufacturers|factory|factories|industrial|production line|"
                      "machinery|fabrication",
                      "Plant Manager|VP Operations|Head of Procurement|Director of Manufacturing"),
    "Logistics": ("logistics|supply chain|freight|shipping|warehouse|warehousing|fleet|transportation|delivery",
                  "Head of Logistics|Supply Chain Director|VP Operations|Fleet Manager"),
    "Education": ("education|school|schools|university|universities|edtech|students|teachers|e-learning",
                  "Head of Learning|Dean|IT Director|Director of Admissions"),
    "Real Estate": ("real estate|property|properties|proptech|realtor|brokerage|landlords|construction",
                    "Managing Director|Property Director|Head of Development|Operations Manager"),
    "Marketing and Advertising": ("marketing agency|agencies|advertising|creative agency|seo|media buying|"
                                  "digital agency",
                                  "Agency Founder|Managing Director|Head of Growth|Account Director"),
    "Professional Services": ("consulting|consultancy|consultants|law firm|legal|accounting|accountants|"
                              "recruitment|staffing|professional services",
                              "Managing Partner|Operations Director|Head of Business Development|Founder"),
    "Cybersecurity": ("cybersecurity|cyber security|infosec|threat detection|endpoint security|zero trust",
                      "Chief Information Security Officer|Head of Security|IT Director|VP Engineering"),
    "Hospitality": ("hotel|hotels|hospitality|restaurant|restaurants|travel|tourism",
                    "General Manager|Revenue Manager|Operations Director|Owner"),
    "Energy": ("energy|utilities|utility|solar|renewable|oil and gas|power grid",
               "Head of Operations|Sustainability Director|Procurement Manager|Chief Engineer"),
}

# Buyer functions named on the page -> titles
FUNCTIONS = {
    "sales teams|sales leaders|revenue teams|sdrs|account executives": "VP Sales|Head of Sales|Sales Director",
    "marketing teams|marketers|demand generation": "Chief Marketing Officer|Head of Marketing|Demand Generation Manager",
    "engineering teams|engineers|developers": "VP Engineering|Chief Technology Officer",
    "finance teams|accounting teams|controllers": "Chief Financial Officer|Finance Director",
    "hr teams|people teams|recruiters": "Head of People|HR Director",
    "it teams|it leaders|system administrators": "IT Director|Chief Information Officer",
    "operations teams|ops teams": "Chief Operating Officer|Operations Manager",
    "founders|business owners": "Founder|Chief Executive Officer",
    "customer support|support teams|customer success": "Head of Customer Success|Support Director",
    "compliance teams|risk teams": "Head of Compliance|Chief Risk Officer",
}

GEOGRAPHIES = {
    "United States": "united states|usa|u.s.|north america|american companies",
    "Canada": "canada|canadian",
    "United Kingdom": "united kingdom|uk|britain|british",
    "Germany": "germany|german|dach", "France": "france|french", "Netherlands": "netherlands|dutch",
    "Europe": "europe|european|emea|eu", "Australia": "australia|australian|anz", "India": "india|indian",
    "Pakistan": "pakistan|pakistani", "United Arab Emirates": "uae|united arab emirates|dubai",
    "Saudi Arabia": "saudi arabia|ksa", "Singapore": "singapore", "Middle East": "middle east|mena|gcc",
    "Asia Pacific": "asia pacific|apac|southeast asia", "Latin America": "latin america|latam|brazil|mexico",
    "Africa": "africa|african",
}

REGIONS = {
    "europe": {"united kingdom", "germany", "france", "netherlands", "spain", "italy", "sweden", "ireland",
               "poland", "denmark", "norway", "finland", "belgium", "austria", "switzerland", "portugal"},
    "middle east": {"united arab emirates", "saudi arabia", "qatar", "kuwait", "oman", "bahrain", "jordan"},
    "asia pacific": {"australia", "new zealand", "singapore", "india", "japan", "pakistan", "indonesia", "malaysia"},
    "latin america": {"brazil", "mexico", "argentina", "chile", "colombia", "peru"},
    "africa": {"nigeria", "kenya", "south africa", "egypt", "ghana", "morocco"},
}

# size cue -> (employee_min, employee_max)
SIZES = {
    "startups|start-ups|early-stage": (1, 50),
    "small businesses|small business|smbs|smb|small teams": (1, 100),
    "mid-market|mid market|midmarket|scale-ups|scaleups|growing companies|growing teams": (50, 1000),
    "enterprise|enterprises|large organizations|large organisations|fortune 500": (1000, 10000),
}

TECH = ("salesforce|hubspot|pipedrive|zoho|marketo|slack|microsoft 365|google workspace|aws|azure|google cloud|"
        "kubernetes|docker|shopify|magento|woocommerce|sap|netsuite|snowflake|databricks|stripe|zendesk|jira|"
        "django|react|postgresql").split("|")

FUNDING = {"Seed": "seed stage|seed-stage|pre-seed", "Series A": "series a", "Series B": "series b",
           "Series C+": "series c|series d|growth stage", "Bootstrapped": "bootstrapped"}

SENIORITY = {"c_level": ("chief", "founder", "owner", "managing partner", "ceo", "cto", "cfo"),
             "vp": ("vp ", "vice president"), "head": ("head of",), "director": ("director",),
             "manager": ("manager", "lead")}

DEFAULT_NEGATIVES = ["student project", "nonprofit volunteer", "job seeker"]

STOPWORDS = frozenset("""a about above after again all also am an and any are around as at be because been before
being below between both but by can could did do does doing down during each easy every few for from further get got
had has have having he her here hers him his how if in into is it its just learn let like make makes many may me more
most must my new no nor not now of off on once one only or other our ours out over own per read same see she should so
some such than that the their theirs them then there these they this those through to too under until up us use used
using very want was we well were what when where which while who whom why will with within without would you your
yours home contact privacy terms policy cookies cookie login sign demo free start started book today help helps
team teams company companies business businesses product products solution solutions service services platform
software customers customer work works built best leading trusted get features pricing blog careers support
resources rights reserved copyright""".split())
