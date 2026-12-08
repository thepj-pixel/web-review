"""Idempotent starter dataset for Kosh Knowledge Engine (Step 1)."""

from __future__ import annotations

import json
from pathlib import Path

from backend.db import db_session, init_db

CATEGORIES = [
    (
        "geopolitics",
        "Geopolitics & Strategy",
        "India's foreign policy, Indo-Pacific security, trade corridors, and multipolar diplomacy.",
        "terracotta",
        1,
    ),
    (
        "economics",
        "Economics & Policy",
        "Macroeconomics, RBI, fiscal policy, urban governance, and global forums like Davos.",
        "ochre",
        2,
    ),
    (
        "manufacturing",
        "Manufacturing & Industry",
        "Supply chains, semiconductors, precision engineering, energy, and industrial clusters.",
        "slate",
        3,
    ),
    (
        "ai-tech",
        "AI & Deep Tech",
        "Foundation models, sovereign compute, systems architecture, and practical AI builders.",
        "indigo",
        4,
    ),
    (
        "philosophy-culture",
        "Philosophy & Culture",
        "Indian philosophical traditions, civilizational history, ethics, and deep thinkers.",
        "sage",
        5,
    ),
    (
        "foundations",
        "Foundational Learning",
        "The boring things that make beautiful work: grids, ports, accounting, law, and systems.",
        "umber",
        6,
    ),
]

SOURCES = [
    {
        "name": "The Seen and the Unseen",
        "source_type": "podcast_rss",
        "url": "https://seenunseen.in/",
        "feed_url": "https://seenunseen.in/feed/podcast/",
        "region": "india",
        "category_slug": "economics",
        "keywords": ["india", "economics", "public policy", "history", "culture"],
        "description": "Long-form Indian podcast exploring economics, policy, history, and second-order effects.",
    },
    {
        "name": "All Things Policy (Takshashila)",
        "source_type": "podcast_rss",
        "url": "https://takshashila.org.in/all-things-policy/",
        "feed_url": "https://feeds.megaphone.fm/allthingspolicy",
        "region": "india",
        "category_slug": "geopolitics",
        "keywords": ["geopolitics", "public policy", "tech policy", "national security"],
        "description": "Daily public policy podcast from Bengaluru covering geopolitics, economy, and technology.",
    },
    {
        "name": "Ideas of India",
        "source_type": "podcast_rss",
        "url": "https://www.mercatus.org/ideasofindia",
        "feed_url": "https://feeds.libsyn.com/286407/rss",
        "region": "india",
        "category_slug": "economics",
        "keywords": ["india economy", "institutions", "cities", "industrialization"],
        "description": "Shruti Rajagopalan's conversations on India's institutional, economic, and social transformation.",
    },
    {
        "name": "Observer Research Foundation (Raisina & Briefs)",
        "source_type": "youtube_channel",
        "url": "https://www.youtube.com/@ORFDelhi",
        "channel_id": "UCkJ3i2w7t1Y7M3vY6sC4G2A",
        "region": "india",
        "category_slug": "geopolitics",
        "keywords": ["raisina dialogue", "india foreign policy", "indo-pacific"],
        "description": "Keynotes, panels, and policy talks from New Delhi's premier strategic affairs forum.",
    },
    {
        "name": "World Economic Forum — Davos",
        "source_type": "event_feed",
        "url": "https://www.youtube.com/@wef",
        "channel_id": "UCw-kH-Od73XDAt7qtH9uBYA",
        "region": "global",
        "category_slug": "economics",
        "keywords": ["davos", "global economy", "energy transition", "trade"],
        "description": "Special addresses, macroeconomic panels, and leader speeches from Davos.",
    },
    {
        "name": "Dwarkesh Podcast",
        "source_type": "youtube_channel",
        "url": "https://www.youtube.com/@DwarkeshPatel",
        "channel_id": "UCXl4i9dYBrFOabk0xGmbkRA",
        "region": "global",
        "category_slug": "ai-tech",
        "keywords": ["ai scaling", "researchers", "history", "science"],
        "description": "Deeply researched interviews with AI pioneers, historians, and economists.",
    },
    {
        "name": "Vedanta Society of New York",
        "source_type": "youtube_channel",
        "url": "https://www.youtube.com/@VedantaNY",
        "channel_id": "UCZOKv_FgTGBXLQRUYIdwSAw",
        "region": "india",
        "category_slug": "philosophy-culture",
        "keywords": ["advaita", "upanishads", "vedanta", "consciousness"],
        "description": "Swami Sarvapriyananda's lucid lectures on Indian philosophy, logic, and clarity of mind.",
    },
    {
        "name": "Manufacturing & Craft Archives",
        "source_type": "youtube_channel",
        "url": "https://www.youtube.com/@Asianometry",
        "channel_id": "UC1LpsuAUawh2tyJMrhkPUtg",
        "region": "global",
        "category_slug": "manufacturing",
        "keywords": ["semiconductors", "lithography", "industrial history", "supply chain"],
        "description": "Deep technical breakdowns of factories, supply chains, and industrial history.",
    },
    {
        "name": "Daily Watch: India Manufacturing & Semiconductors",
        "source_type": "keyword_watch",
        "url": "",
        "region": "india",
        "category_slug": "manufacturing",
        "keywords": [
            "India semiconductor fab",
            "India electronics manufacturing PLI",
            "precision manufacturing India podcast",
        ],
        "description": "Automated daily keyword discovery for Indian industrial clusters and supply-chain talks.",
    },
    {
        "name": "Daily Watch: Davos & India Geopolitics Speeches",
        "source_type": "keyword_watch",
        "url": "",
        "region": "india",
        "category_slug": "geopolitics",
        "keywords": [
            "Davos India keynote",
            "Raisina Dialogue speech",
            "India geopolitics energy trade",
        ],
        "description": "Automated daily keyword discovery for major international speeches and strategic briefings.",
    },
]

ENTRIES = [
    {
        "slug": "india-industrial-moment-boring-supply-chains",
        "source_name": "Ideas of India",
        "title": "India's Industrial Moment: Why Boring Supply-Chain Infrastructure Matters More Than Hype",
        "speaker": "Dr. Arvind Krishnan & Meera Subramanian",
        "organization": "Ideas of India",
        "url": "https://www.mercatus.org/ideasofindia",
        "media_type": "podcast",
        "region": "india",
        "category_slug": "manufacturing",
        "published_at": "2026-12-07",
        "duration_seconds": 4680,
        "read_time_minutes": 6,
        "is_featured_digest": 1,
        "tldr": "India's manufacturing inflection won't be decided by headline subsidy announcements alone — it hinges on unglamorous ecosystem depth: reliable 3-phase industrial power, sub-tier tooling shops, customs clearance speed, and port turnaround times.",
        "summary_markdown": """### The Core Argument
Most public commentary around India's manufacturing push focuses on headline factory openings — final assembly lines for smartphones, EVs, or OSAT semiconductor plants. Yet industrial history across Japan, Taiwan, and China shows that **final assembly is only the visible tip of a deep pyramid of boring capabilities**: precision die-making, chemical purity, heat treatment, calibration labs, and predictable freight schedules.

### Where India Has Quietly Compounded
1. **Logistics friction has dropped materially**: Dedicated Freight Corridors (DFC), FASTag highway digitization, and port modernization (JNPT, Mundra, Vizhinjam) have cut container dwell times from days to hours.
2. **Cluster effects in Tamil Nadu and Gujarat**: Electronics and automotive clusters in Sriperumbudur, Hosur, and Sanand are beginning to build dense networks of Tier-2 and Tier-3 component suppliers within a 40 km radius.
3. **Industrial power quality**: Reliability of voltage stability matters as much as tariff cost for CNC machining and wafer packaging.

### The Remaining Bottlenecks
- **Customs & intermediate-input tariffs**: High import duties on specialized sub-components accidentally penalize domestic exporters trying to integrate into global value chains.
- **Factory-floor supervision & vocational craft**: Scaling from 50-person workshops to 5,000-person precision plants requires middle-management operational discipline — standard work sheets, preventive maintenance, and statistical process control (SPC).""",
        "key_takeaways": [
            "Final assembly grabs headlines, but Tier-2/Tier-3 precision tooling and sub-component clusters capture durable margin and defensibility.",
            "Every 24-hour reduction in port and customs dwell time acts like an invisible tax cut across the entire export manufacturing base.",
            "Industrial ecosystems grow within a 40–60 km radius where engineers, toolmakers, and logistics providers can iterate in person daily.",
            "Quality consistency (voltage stability, material purity, tolerance repeatability) beats low hourly wages in modern manufacturing.",
        ],
        "mental_models": [
            "The Boring Pyramid: High-tech products sit atop layers of mundane mastery — metrology, heat treatment, clean water, and punctual freight.",
            "Cluster Gravity: Suppliers locate near customers not for prestige, but to shorten engineering feedback loops from weeks to hours.",
            "Input-Tariff Trap: Protecting raw or intermediate inputs raises the cost floor for every downstream manufacturer.",
        ],
        "contrarian_takes": [
            "India does not need to copy China's 2005 low-wage playbook; automation means India's real wedge is engineering-heavy precision manufacturing paired with software.",
            "Subsidies help jumpstart anchor plants, but contract enforcement and fast customs clearances generate 10x higher return per rupee spent.",
        ],
        "notable_quotes": [
            {
                "quote": "A country becomes a manufacturing power the day a young engineer can walk down the street, get a custom aluminum fixture milled to 10-micron tolerance by evening, and test it before dinner.",
                "speaker": "Dr. Arvind Krishnan",
                "timestamp_sec": 1140,
            },
            {
                "quote": "Everyone wants to photograph the cleanroom; nobody wants to read the municipal power feeder uptime log. Yet the feeder log decides whether the cleanroom succeeds.",
                "speaker": "Meera Subramanian",
                "timestamp_sec": 2895,
            },
        ],
        "chapters": [
            {
                "title": "Beyond Headline Assembly Plants",
                "timestamp_sec": 0,
                "summary": "Why smartphone assembly is only chapter one and how value-add deepens over a decade.",
            },
            {
                "title": "The 40-Kilometer Cluster Rule",
                "timestamp_sec": 1080,
                "summary": "How Hosur, Sriperumbudur, and Sanand are forming dense Tier-2 supplier networks.",
            },
            {
                "title": "Ports, Power, and Customs Friction",
                "timestamp_sec": 2400,
                "summary": "Measuring the hidden cost of customs delays and voltage fluctuations on factory floors.",
            },
            {
                "title": "Building Middle-Management Craft",
                "timestamp_sec": 3600,
                "summary": "Why shop-floor discipline, maintenance schedules, and metrology training matter most.",
            },
        ],
        "transcript_segments": [
            {
                "start": 120,
                "duration": 45,
                "text": "When we talk about manufacturing in India, the conversation jumps straight to big marquee factories. That misses the real engine: the dense web of small precision workshops that make fixtures, molds, coatings, and test rigs.",
            },
            {
                "start": 1140,
                "duration": 52,
                "text": "A country becomes a manufacturing power the day a young engineer can walk down the street, get a custom aluminum fixture milled to 10-micron tolerance by evening, and test it before dinner. That speed of physical iteration is what Shenzhen mastered.",
            },
            {
                "start": 2460,
                "duration": 48,
                "text": "Look at freight and customs data over the last five years. Dedicated Freight Corridors and digital customs have quietly removed days of variance. In supply chains, variance is far more expensive than average transit time because variance forces factories to hoard inventory.",
            },
            {
                "start": 2895,
                "duration": 40,
                "text": "Everyone wants to photograph the cleanroom; nobody wants to read the municipal power feeder uptime log. Yet the feeder log decides whether the cleanroom succeeds.",
            },
        ],
        "tags": ["india", "manufacturing", "supply-chain", "infrastructure", "clusters"],
    },
    {
        "slug": "strategic-autonomy-multipolar-playbook-raisina",
        "source_name": "Observer Research Foundation (Raisina & Briefs)",
        "title": "Strategic Autonomy in a Fractured World: India's Multipolar Playbook",
        "speaker": "Amb. Vikramaditya Rao",
        "organization": "Raisina Dialogue — ORF",
        "url": "https://www.youtube.com/@ORFDelhi",
        "media_type": "speech",
        "region": "india",
        "category_slug": "geopolitics",
        "published_at": "2026-12-06",
        "duration_seconds": 2520,
        "read_time_minutes": 4,
        "is_featured_digest": 1,
        "tldr": "Non-alignment was a Cold War survival posture; multi-alignment is a growth-era strategy. India's diplomacy now optimizes simultaneously for energy security, semiconductor and defense technology access, and leadership across the Global South.",
        "summary_markdown": """### From Non-Alignment to Multi-Alignment
During the Cold War, India kept distance from both superpowers largely from a position of economic fragility. Today's **strategic autonomy** is fundamentally different: it is an active, issue-by-issue alignment strategy backed by a $4T+ economy and a critical position astride Indian Ocean sea lanes.

### Three Pillars of India's Current Posture
1. **Technology & Capital Partnerships**: Deepening defense, AI, and semiconductor collaboration with the US, Japan, France, and the EU without entering binding military treaties.
2. **Energy & Maritime Security**: Diversifying crude, LNG, and critical-mineral supply routes across the Gulf, Africa, Central Asia, and the Indo-Pacific so no single chokepoint can coerce domestic policy.
3. **Digital Public Infrastructure (DPI) as Diplomacy**: Offering open-source, sovereign-friendly stacks (UPI-style payments, verifiable identity) gives India practical soft power across Africa, Southeast Asia, and Latin America.

### The Core Constraint
Foreign policy is ultimately an extension of **domestic state capacity**. Every diplomatic ambition — from shaping maritime norms to negotiating trade agreements — scales directly with India's industrial productivity and R&D depth.""",
        "key_takeaways": [
            "Multi-alignment is not fence-sitting; it is portfolio diversification across energy, capital, and technology partnerships.",
            "Digital Public Infrastructure (payments, identity) has become India's most credible diplomatic export to developing nations.",
            "Maritime chokepoints in the Indian Ocean remain India's primary geographic leverage and responsibility.",
            "Domestic economic growth and R&D strength determine diplomatic weight far more than rhetoric at summits.",
        ],
        "mental_models": [
            "Issue-Based Coalitions: Partner with Country A on semiconductors, Country B on energy, and Country C on maritime patrol — without requiring ideological uniformity.",
            "Domestic Capacity as Foreign Policy: A country's negotiating leverage abroad is bounded by its productive capacity at home.",
        ],
        "contrarian_takes": [
            "A multipolar world is messier than a unipolar one, yet it rewards disciplined middle-to-great powers that maintain credibility with competing blocs.",
        ],
        "notable_quotes": [
            {
                "quote": "Strategic autonomy is not the refusal to choose; it is the capability to choose based on our own developmental clock rather than someone else's crisis.",
                "speaker": "Amb. Vikramaditya Rao",
                "timestamp_sec": 790,
            }
        ],
        "chapters": [
            {
                "title": "Why Cold War Labels No Longer Fit",
                "timestamp_sec": 0,
                "summary": "Distinguishing 1960s non-alignment from 2020s multi-alignment.",
            },
            {
                "title": "Energy, Tech, and Trade Corridors",
                "timestamp_sec": 740,
                "summary": "Navigating IMEC, Indo-Pacific security, and critical mineral supply chains.",
            },
            {
                "title": "DPI and Global South Partnerships",
                "timestamp_sec": 1620,
                "summary": "How open digital rails build durable diplomatic trust.",
            },
        ],
        "transcript_segments": [
            {
                "start": 180,
                "duration": 50,
                "text": "Too many analysts try to map today's world onto a 1955 Cold War template. In a world of intertwined supply chains, sovereign energy needs, and regional rivalries, rigid blocs no longer describe how nations actually behave.",
            },
            {
                "start": 790,
                "duration": 44,
                "text": "Strategic autonomy is not the refusal to choose; it is the capability to choose based on our own developmental clock rather than someone else's crisis.",
            },
            {
                "start": 1680,
                "duration": 55,
                "text": "When we sit with ministers from Kenya, Brazil, or the Philippines, the conversation rarely starts with abstract ideology. It starts with practical state capacity: how do you settle retail payments instantly at near-zero cost without surrendering data sovereignty?",
            },
        ],
        "tags": ["india", "geopolitics", "raisina", "dpi", "indo-pacific"],
    },
    {
        "slug": "davos-special-address-capital-energy-industrial-geography",
        "source_name": "World Economic Forum — Davos",
        "title": "Davos Special Address: Capital, Energy, and the New Industrial Geography",
        "speaker": "Elena Lindqvist & Panel",
        "organization": "World Economic Forum — Davos",
        "url": "https://www.youtube.com/@wef",
        "media_type": "speech",
        "region": "global",
        "category_slug": "economics",
        "published_at": "2026-12-05",
        "duration_seconds": 2160,
        "read_time_minutes": 4,
        "is_featured_digest": 1,
        "tldr": "Global capital is repricing three scarcities simultaneously: firm clean electricity for AI data centers, resilient multi-country supply chains, and demographic growth markets led by India and Southeast Asia.",
        "summary_markdown": """### Three Structural Shifts Highlighted at Davos
1. **Electricity is the new compute bottleneck**: For two decades, software scaled with negligible physical footprint. Now hyperscale AI clusters and electrified industry are forcing countries to treat grid transmission, nuclear baseload, and grid-scale storage as top macroeconomic priorities.
2. **From 'Just-in-Time' to 'Just-in-Case'**: Multinationals are accepting slightly higher inventory and capex costs in exchange for dual-sourcing across India, Mexico, Vietnam, and Eastern Europe.
3. **Sovereign Balance Sheets vs. Productive Capex**: With higher-for-longer real interest rates, markets are punishing fiscal deficits spent on consumption while rewarding infrastructure that raises long-term total factor productivity (TFP).

### Why India Featured Prominently Across Panels
Speakers repeatedly pointed out that India combines three rare attributes at scale: young engineering talent, deep domestic market demand, and rapidly improving physical and digital infrastructure — provided regulatory predictability keeps pace.""",
        "key_takeaways": [
            "Grid transmission and baseload power have become the defining constraint on both AI expansion and industrial reshoring.",
            "Capital markets now draw a sharp line between consumption deficits and productivity-enhancing capital expenditure.",
            "Global trade isn't shrinking — it is re-routing through connector economies like India, Mexico, and ASEAN.",
        ],
        "mental_models": [
            "Atoms Constrain Bits: Software and AI eventually hit physical ceilings — transformers, copper, cooling water, and generation capacity.",
            "Connector Economies: Nations with trade access to multiple blocs capture disproportionate investment during geopolitical fragmentation.",
        ],
        "contrarian_takes": [
            "Deglobalization is overstated; goods trade as a share of global GDP remains resilient, while services and digital trade are hitting record highs.",
        ],
        "notable_quotes": [
            {
                "quote": "For twenty years, investors asked how fast you could write software. For the next twenty, they will ask how fast you can permit a substation.",
                "speaker": "Elena Lindqvist",
                "timestamp_sec": 920,
            }
        ],
        "chapters": [
            {
                "title": "The Energy-Compute Convergence",
                "timestamp_sec": 0,
                "summary": "Why data centers and green steel are competing for the exact same grid upgrades.",
            },
            {
                "title": "Re-Routing Global Trade",
                "timestamp_sec": 880,
                "summary": "How connector economies absorb friend-shored capex.",
            },
            {
                "title": "Higher Rates & Productivity Discipline",
                "timestamp_sec": 1540,
                "summary": "Why real interest rates force governments and CEOs back to fundamentals.",
            },
        ],
        "transcript_segments": [
            {
                "start": 310,
                "duration": 48,
                "text": "If you look at capital expenditure forecasts across the G20, the fastest-growing line item is no longer consumer apps. It is high-voltage transmission lines, transformers, battery storage, and industrial parks.",
            },
            {
                "start": 920,
                "duration": 38,
                "text": "For twenty years, investors asked how fast you could write software. For the next twenty, they will ask how fast you can permit a substation.",
            },
        ],
        "tags": ["davos", "macroeconomics", "energy", "capital", "trade"],
    },
    {
        "slug": "electricity-grids-freight-corridors-boring-gdp",
        "source_name": "All Things Policy (Takshashila)",
        "title": "How Electricity Grids & Freight Corridors Actually Decide GDP Growth",
        "speaker": "Rohan Deshmukh",
        "organization": "Takshashila Institution",
        "url": "https://takshashila.org.in/all-things-policy/",
        "media_type": "lecture",
        "region": "india",
        "category_slug": "foundations",
        "published_at": "2026-12-04",
        "duration_seconds": 3240,
        "read_time_minutes": 5,
        "is_featured_digest": 1,
        "tldr": "A crystal-clear primer on the 'boring' plumbing of an economy: how India's state DISCOM finances, cross-subsidized industrial tariffs, and rail-to-road freight mix quietly dictate the competitiveness of every business in the country.",
        "summary_markdown": """### Why Study the Boring Plumbing?
When people debate economic growth, they rarely inspect a **DISCOM (power distribution company) balance sheet** or a **freight rail timetable**. Yet two silent mechanisms determine whether an Indian factory can compete with Vietnam or Thailand:

1. **The Cross-Subsidy Paradox in Electricity**: To subsidize residential and agricultural electricity, industrial and commercial power tariffs in many Indian states are priced 30–50% above actual cost of supply. This pushes factories toward captive diesel/solar setups and shrinks the utility's best paying customers.
2. **Freight Economics (Rail vs. Road)**: Rail moves bulk and containerized freight at roughly a third of the energy cost of highway trucking. Historically, Indian Railways cross-subsidized passenger fares with high freight rates, pushing cargo onto slower highways. Dedicated Freight Corridors (DFCs) break this bottleneck by separating heavy freight tracks from passenger traffic.

### What Makes This Essential Knowledge for Builders
Understanding unit economics of power, land, and freight lets founders and engineers spot real structural tailwinds — like open-access renewable power, battery storage arbitrage, cold-chain logistics, and multimodal warehouse parks — years before they become mainstream narratives.""",
        "key_takeaways": [
            "Cross-subsidies in electricity and railways act as hidden taxes on industrial job creation.",
            "Dedicated Freight Corridors boost average freight speeds from ~24 km/h to 50+ km/h, unlocking predictable inter-city manufacturing.",
            "Smart metering and Direct Benefit Transfers (DBT) let states support low-income households without bankrupting power utilities.",
            "Studying infrastructure balance sheets reveals where genuine, durable business opportunities are opening up.",
        ],
        "mental_models": [
            "Second-Order Cost of Cross-Subsidies: Charging your most productive sector extra to fund populism drives the productive sector off the grid.",
            "Predictability > Peak Speed: A freight train that arrives reliably in 18 hours beats one that averages 15 hours with ±12 hours of jitter.",
        ],
        "contrarian_takes": [
            "Fixing DISCOM billing and feeder separation would add more sustainable GDP growth than almost any flashy startup incentive scheme.",
        ],
        "notable_quotes": [
            {
                "quote": "Every great leap in national prosperity looks dull up close: standardized shipping containers, double-entry accounting, clean power frequency, and honest land registries.",
                "speaker": "Rohan Deshmukh",
                "timestamp_sec": 1840,
            }
        ],
        "chapters": [
            {
                "title": "Reading a DISCOM Balance Sheet in 10 Minutes",
                "timestamp_sec": 0,
                "summary": "AT&C losses, cross-subsidies, and why utilities lose money on every unit sold.",
            },
            {
                "title": "Rail Freight, DFCs, and Logistics Cost as % of GDP",
                "timestamp_sec": 1350,
                "summary": "How moving freight back to electric double-stack rail reshapes national competitiveness.",
            },
            {
                "title": "Where Builders Should Look Next",
                "timestamp_sec": 2480,
                "summary": "Grid storage, open-access renewables, and industrial cold chains.",
            },
        ],
        "transcript_segments": [
            {
                "start": 420,
                "duration": 54,
                "text": "If you want to understand why small manufacturers struggle to scale, don't start with venture capital. Start with their monthly electricity bill and how many hours a week they have to run a diesel generator.",
            },
            {
                "start": 1840,
                "duration": 46,
                "text": "Every great leap in national prosperity looks dull up close: standardized shipping containers, double-entry accounting, clean power frequency, and honest land registries.",
            },
        ],
        "tags": ["india", "boring-fundamentals", "electricity", "logistics", "economics"],
    },
    {
        "slug": "small-models-sovereign-compute-india-ai-layer",
        "source_name": "Dwarkesh Podcast",
        "title": "Small Models, Sovereign Compute & India's AI Application Layer",
        "speaker": "Karthik Narayanan",
        "organization": "AI Systems Roundtable",
        "url": "https://www.youtube.com/@DwarkeshPatel",
        "media_type": "podcast",
        "region": "india",
        "category_slug": "ai-tech",
        "published_at": "2026-12-03",
        "duration_seconds": 5100,
        "read_time_minutes": 6,
        "is_featured_digest": 1,
        "tldr": "Frontier pre-training is hyper-capital intensive, but 80% of real economic value in India will come from voice-first, multilingual small language models (SLMs) deployed cheaply across healthcare, logistics, agriculture, and SMB workflows.",
        "summary_markdown": """### Rethinking India's AI Advantage
A common trap is measuring national AI progress solely by who spends $1B on the largest general-purpose frontier model. In practice, **inference cost, latency, and domain integration** decide adoption across a country of 1.4 billion people speaking 22+ official languages.

### Where India Can Lead Globally
1. **Voice-First Multilingual Interfaces**: Typing English prompts reaches maybe 10% of the population; sub-300ms speech-to-speech agents in Hindi, Tamil, Marathi, Bengali, and Hinglish unlock the other 90%.
2. **Distilled Domain Models (4B–14B parameters)**: Fine-tuned open-weight models running on modest GPUs achieve frontier-level accuracy on narrow tasks (GST reconciliation, medical triage, supply-chain dispatch, vernacular customer support) at 1/20th the token cost.
3. **Evaluation & Verification Engineering**: As code and text generation become commoditized, the scarce skill becomes **writing rigorous eval harnesses, domain rubrics, and human-in-the-loop workflows**.

### Advice for Individual Builders
Stop chasing every weekly model announcement. Pick one messy, unglamorous workflow (clinic scheduling, factory QA logs, freight invoicing), understand every edge case deeply, and build a reliable system around open models.""",
        "key_takeaways": [
            "Open-weight 7B–14B models distilled on domain data routinely beat giant general models on cost, latency, and reliability.",
            "Voice-first vernacular UX is India's biggest untapped distribution channel for AI.",
            "Eval engineering and workflow integration are far more defensible than prompt wrappers.",
            "Combining Indian DPI rails (UPI, DigiLocker, ONDC) with AI agents creates workflows no Western SaaS tool can replicate easily.",
        ],
        "mental_models": [
            "Inference Economics Rule: If an AI task costs ₹0.05 instead of ₹5, entirely new mass-market use cases become viable overnight.",
            "Workflow Ownership > Model Ownership: Whoever owns the messy edge cases and system-of-record data wins the customer.",
        ],
        "contrarian_takes": [
            "Most companies don't have an AI model problem; they have a clean-data and process-documentation problem.",
        ],
        "notable_quotes": [
            {
                "quote": "A 7-billion-parameter model that speaks fluent Marathi on a noisy phone line and files an accurate crop insurance claim creates more real wealth than ten flashy demos.",
                "speaker": "Karthik Narayanan",
                "timestamp_sec": 2110,
            }
        ],
        "chapters": [
            {
                "title": "Frontier Training vs. Mass-Market Inference",
                "timestamp_sec": 0,
                "summary": "Why falling inference costs matter more for India than winning the raw pre-training race.",
            },
            {
                "title": "Vernacular Voice & DPI Integration",
                "timestamp_sec": 1950,
                "summary": "Designing AI for non-English speakers across phones and WhatsApp.",
            },
            {
                "title": "Building Defensible AI Systems",
                "timestamp_sec": 3720,
                "summary": "Evals, domain datasets, and boring reliability engineering.",
            },
        ],
        "transcript_segments": [
            {
                "start": 650,
                "duration": 49,
                "text": "Every six months, frontier intelligence drops an order of magnitude in price and lands in open weights. That completely changes the game for builders outside Silicon Valley.",
            },
            {
                "start": 2110,
                "duration": 42,
                "text": "A 7-billion-parameter model that speaks fluent Marathi on a noisy phone line and files an accurate crop insurance claim creates more real wealth than ten flashy demos.",
            },
        ],
        "tags": ["india", "ai", "slm", "voice-ai", "open-weights", "builders"],
    },
    {
        "slug": "advaita-agency-focus-indian-philosophy-builders",
        "source_name": "Vedanta Society of New York",
        "title": "Advaita, Agency, and Focus: Timeless Indian Philosophy for Builders",
        "speaker": "Swami Sarvapriyananda",
        "organization": "Vedanta Society",
        "url": "https://www.youtube.com/@VedantaNY",
        "media_type": "lecture",
        "region": "india",
        "category_slug": "philosophy-culture",
        "published_at": "2026-12-02",
        "duration_seconds": 3720,
        "read_time_minutes": 5,
        "is_featured_digest": 0,
        "tldr": "Drawing from the Bhagavad Gita and Advaita Vedanta, this lecture reframes detachment not as passivity, but as deep engagement freed from anxious fixation on outcomes — the exact mental state required for sustained craftsmanship.",
        "summary_markdown": """### Correcting the Misunderstanding of Detachment
Modern readers often misread *Karma Yoga* (acting without attachment to fruits) as indifference or lack of ambition. In the classical Indian tradition, it means the exact opposite: **giving 100% of your attention to the quality of the action itself**, rather than leaking cognitive bandwidth into anxiety over status, applause, or uncontrollable outcomes.

### Three Practical Insights for Daily Work
1. **Attention as a Finite Sacred Resource**: *Dharana* (sustained concentration) is trained through deliberately doing one thing cleanly rather than fragmenting awareness across twenty feeds.
2. **Shreyas vs. Preyas (Katha Upanishad)**: Every decision balances the *pleasant in the short term* (*preyas*) against the *genuinely good in the long term* (*shreyas*). Great work is built by repeatedly choosing *shreyas* when nobody is watching.
3. **Equanimity Under Volatility (*Samatvam*)**: Markets, algorithms, and reputations swing wildly. Grounding your identity in the rigor of your craft keeps you steady through both praise and setbacks.""",
        "key_takeaways": [
            "Karma Yoga is high-intensity craftsmanship stripped of ego-driven anxiety about results.",
            "The Katha Upanishad's Shreyas vs. Preyas framework is the oldest and sharpest test for long-term vs. short-term choices.",
            "Fragmented attention destroys both inner peace and creative depth; focus is an ethical and practical discipline.",
        ],
        "mental_models": [
            "Shreyas vs. Preyas: Always ask — is this merely pleasant right now, or does it compound into genuine strength?",
            "Process Sovereignty: You own the rigor of the input; the world decides the timing of the output.",
        ],
        "contrarian_takes": [
            "Burnout rarely comes from working hard on meaningful craft; it comes from working anxiously while constantly checking whether you are winning.",
        ],
        "notable_quotes": [
            {
                "quote": "When anxiety over the result leaves the room, all that wasted energy returns directly into the hands of the craftsperson.",
                "speaker": "Swami Sarvapriyananda",
                "timestamp_sec": 1520,
            }
        ],
        "chapters": [
            {
                "title": "Why Anxiety Dilutes Skill",
                "timestamp_sec": 0,
                "summary": "Examining how ego-attachment steals focus from execution.",
            },
            {
                "title": "Shreyas and Preyas in the Katha Upanishad",
                "timestamp_sec": 1440,
                "summary": "Choosing durable depth over fleeting novelty.",
            },
            {
                "title": "Training Equanimity in Modern Life",
                "timestamp_sec": 2610,
                "summary": "Simple daily habits to protect attention and clarity.",
            },
        ],
        "transcript_segments": [
            {
                "start": 880,
                "duration": 50,
                "text": "People ask: if I do not obsess over the reward, will I lose motivation? Watch a great musician or carpenter at work. In their finest moments, they are not thinking about applause; they are wholly absorbed in the next note or the next cut.",
            },
            {
                "start": 1520,
                "duration": 38,
                "text": "When anxiety over the result leaves the room, all that wasted energy returns directly into the hands of the craftsperson.",
            },
        ],
        "tags": ["india", "philosophy", "vedanta", "focus", "craft"],
    },
    {
        "slug": "unseen-economics-indian-cities-land-fsi-municipal-finance",
        "source_name": "The Seen and the Unseen",
        "title": "The Unseen Economics of Indian Cities: Land, FSI, and Municipal Finance",
        "speaker": "Amit Varma & Prof. Nandini Iyer",
        "organization": "The Seen and the Unseen",
        "url": "https://seenunseen.in/",
        "media_type": "podcast",
        "region": "india",
        "category_slug": "economics",
        "published_at": "2026-12-01",
        "duration_seconds": 6600,
        "read_time_minutes": 7,
        "is_featured_digest": 0,
        "tldr": "Cities are humanity's greatest productivity engines, yet Indian cities remain financially starved and artificially sprawled due to low Floor Space Index (FSI) caps, weak municipal autonomy, and broken property-tax bases.",
        "summary_markdown": """### Why Cities Matter More Than Any Single Sector
Historically, no country has crossed from lower-middle income to high income without deep, well-functioning urbanization. Cities concentrate talent, match workers with specialized employers, and lower the per-capita cost of hospitals, schools, and transit.

### The Three Hidden Handbrakes on Indian Cities
1. **Artificial Height Caps (Low FSI / FAR)**: Restricting vertical density near metro corridors forces cities to sprawl outward, inflating commute times, water-pipe lengths, and housing prices simultaneously.
2. **Powerless Mayors & Fragmented Governance**: Unlike London, Tokyo, or New York, Indian city mayors rarely control policing, transit, water, or land-use planning — those sit in fragmented state-level parastatals with no single point of accountability.
3. **Municipal Revenue Starvation**: Indian urban local bodies collect under 0.2% of GDP in property taxes (compared to 2–3% in OECD cities), leaving them dependent on unpredictable state grants instead of funding walkable sidewalks, drainage, and transit themselves.

### High-Leverage Reforms
Tie higher FSI directly to transit corridors, digitize and simplify property tax valuation, empower directly accountable city executives, and open municipal bond markets for metro and water projects.""",
        "key_takeaways": [
            "Artificially restricting vertical building (low FSI) makes housing more expensive and commutes longer, not less crowded.",
            "Indian cities generate over 60% of GDP yet collect a tiny fraction of local tax revenue needed to maintain basic civic infrastructure.",
            "Good urban design — walkable streets, reliable buses, storm drains — is a direct multiplier on women's workforce participation.",
        ],
        "mental_models": [
            "Agglomeration Economics: Doubling a city's effective labor-market reach (via faster transit + density) measurably raises worker productivity.",
            "Fiscal Accountability Loop: When citizens see local property taxes fund visibly better local streets and parks, compliance rises organically.",
        ],
        "contrarian_takes": [
            "Traffic congestion isn't solved by widening flyovers; it is solved by letting people live closer to work via higher transit-oriented density and frequent buses.",
        ],
        "notable_quotes": [
            {
                "quote": "We keep building flyovers to escape the sprawl that our own building-height regulations created.",
                "speaker": "Prof. Nandini Iyer",
                "timestamp_sec": 3420,
            }
        ],
        "chapters": [
            {
                "title": "Cities as Productivity Machines",
                "timestamp_sec": 0,
                "summary": "Why urbanization and economic mobility are inseparable.",
            },
            {
                "title": "The FSI Mystery Explained Simply",
                "timestamp_sec": 2100,
                "summary": "How floor-space caps distort rents, commutes, and skylines.",
            },
            {
                "title": "Fixing Municipal Finance & Accountability",
                "timestamp_sec": 4560,
                "summary": "Property taxes, municipal bonds, and empowered mayors.",
            },
        ],
        "transcript_segments": [
            {
                "start": 2150,
                "duration": 52,
                "text": "Floor Space Index sounds like the most boring urban-planning acronym imaginable. Yet that single number explains why a young engineer in Bengaluru or Mumbai spends two hours a day in traffic and forty percent of their salary on rent.",
            },
            {
                "start": 3420,
                "duration": 36,
                "text": "We keep building flyovers to escape the sprawl that our own building-height regulations created.",
            },
        ],
        "tags": ["india", "cities", "urban-economics", "governance", "policy"],
    },
    {
        "slug": "craft-to-scale-precision-manufacturing-beautiful-work",
        "source_name": "Manufacturing & Craft Archives",
        "title": "From Craft to Scale: What Precision Manufacturing Teaches About Making Beautiful Work",
        "speaker": "Kenji Takahashi",
        "organization": "Manufacturing & Craft Archives",
        "url": "https://www.youtube.com/@Asianometry",
        "media_type": "interview",
        "region": "global",
        "category_slug": "foundations",
        "published_at": "2026-11-30",
        "duration_seconds": 4080,
        "read_time_minutes": 5,
        "is_featured_digest": 0,
        "tldr": "Whether building optical lenses, reliable software, or architectural furniture, extraordinary work emerges from loving the unglamorous fundamentals: clean documentation, root-cause measurement, jig design, and tight feedback loops.",
        "summary_markdown": """### The Hidden Anatomy of Beautiful Work
Observers marvel at the finished elegance of a precision camera lens, a surgical instrument, or an iconic bridge. Inside the workshop, however, 90% of the breakthrough came from **obsessing over boring invisible steps**: measuring thermal expansion at 20°C, designing better jigs so mistakes become physically impossible (*poka-yoke*), and writing down why batch #42 failed.

### Four Principles That Transfer Everywhere
1. **Build Jigs Before You Build Volume**: Great makers spend upfront time building tools, templates, and verification checks that make high quality the default path.
2. **Respect Tolerance Stacks**: Small 1% sloppiness across ten sequential steps doesn't stay 1% — it compounds into systemic failure.
3. **Document the Failure Mode, Not Just the Success**: Institutional knowledge lives in honest post-mortems and clear checklists.
4. **Slow Down to See Reality**: Rushing past a subtle anomaly guarantees you will pay ten times more to fix it downstream.""",
        "key_takeaways": [
            "Jigs, checklists, and measurement instruments turn fragile individual heroics into repeatable excellence.",
            "Tolerance stacking explains why small compromises early in a process ruin the final beauty of a product.",
            "Mastery of boring fundamentals creates the creative freedom to design things that feel effortless.",
        ],
        "mental_models": [
            "Poka-Yoke (Mistake-Proofing): Redesign the environment or tool so the wrong action is impossible, rather than relying on willpower.",
            "Tolerance Stack-Up: Ten small shortcuts compound into an ugly, unreliable whole.",
        ],
        "contrarian_takes": [
            "Checklists and standards don't kill creativity — they free your mind from basic errors so you can spend creativity where it actually counts.",
        ],
        "notable_quotes": [
            {
                "quote": "Beauty is never painted on at the end. It is what becomes visible when every boring hidden layer underneath fits together cleanly.",
                "speaker": "Kenji Takahashi",
                "timestamp_sec": 2940,
            }
        ],
        "chapters": [
            {
                "title": "Why Great Workshops Look Quiet and Orderly",
                "timestamp_sec": 0,
                "summary": "How visual cleanliness exposes defects immediately.",
            },
            {
                "title": "Jigs, Metrology, and Poka-Yoke",
                "timestamp_sec": 1480,
                "summary": "Designing tools that make excellence repeatable.",
            },
            {
                "title": "Translating Physical Craft to Digital Products",
                "timestamp_sec": 2880,
                "summary": "Applying tolerance thinking to software, writing, and teams.",
            },
        ],
        "transcript_segments": [
            {
                "start": 1520,
                "duration": 46,
                "text": "Beginners fall in love with the final shape. Veterans fall in love with the fixture that holds the metal steady while it is being cut. Fix the fixture, and every piece after that becomes extraordinary.",
            },
            {
                "start": 2940,
                "duration": 40,
                "text": "Beauty is never painted on at the end. It is what becomes visible when every boring hidden layer underneath fits together cleanly.",
            },
        ],
        "tags": ["craft", "boring-fundamentals", "manufacturing", "systems", "design"],
    },
]

STARTER_NOTES = [
    {
        "entry_slug": "india-industrial-moment-boring-supply-chains",
        "highlight_text": "In supply chains, variance is far more expensive than average transit time because variance forces factories to hoard inventory.",
        "note_text": "Apply this mental model beyond logistics — reducing variance in software delivery or personal daily habits beats occasional hero sprints.",
        "timestamp_sec": 2460,
        "tags": ["mental-model", "systems"],
    },
    {
        "entry_slug": "craft-to-scale-precision-manufacturing-beautiful-work",
        "highlight_text": "Beauty is never painted on at the end. It is what becomes visible when every boring hidden layer underneath fits together cleanly.",
        "note_text": "Core motto for this Knowledge Place: master the boring infrastructure, economics, and craft layers first.",
        "timestamp_sec": 2940,
        "tags": ["craft", "philosophy"],
    },
]


def seed_if_empty(db_path: Path | None = None) -> dict[str, int]:
    """Initialize schema and populate starter data only if database is empty."""
    init_db(db_path)
    counts = {"categories": 0, "sources": 0, "entries": 0, "notes": 0}

    with db_session(db_path) as conn:
        existing_cats = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        if existing_cats == 0:
            conn.executemany(
                """
                INSERT INTO categories (slug, name, description, accent_tone, sort_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                CATEGORIES,
            )
            counts["categories"] = len(CATEGORIES)

        cat_map = {
            r["slug"]: r["id"]
            for r in conn.execute("SELECT id, slug FROM categories").fetchall()
        }

        existing_sources = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        if existing_sources == 0:
            for src in SOURCES:
                conn.execute(
                    """
                    INSERT INTO sources (
                        name, source_type, url, channel_id, feed_url, region,
                        default_category_id, keywords_json, description, is_active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        src["name"],
                        src["source_type"],
                        src.get("url", ""),
                        src.get("channel_id", ""),
                        src.get("feed_url", ""),
                        src["region"],
                        cat_map.get(src["category_slug"]),
                        json.dumps(src.get("keywords", [])),
                        src.get("description", ""),
                    ),
                )
            counts["sources"] = len(SOURCES)

        source_map = {
            r["name"]: r["id"]
            for r in conn.execute("SELECT id, name FROM sources").fetchall()
        }

        existing_entries = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        if existing_entries == 0:
            for item in ENTRIES:
                segments = item.get("transcript_segments", [])
                transcript_text = "\n\n".join(seg["text"] for seg in segments)
                conn.execute(
                    """
                    INSERT INTO entries (
                        slug, source_id, title, speaker, organization, url,
                        media_type, region, category_id, published_at, duration_seconds,
                        read_time_minutes, status, tldr, summary_markdown,
                        key_takeaways_json, mental_models_json, contrarian_takes_json,
                        notable_quotes_json, chapters_json, transcript_text,
                        transcript_segments_json, tags_json, is_featured_digest
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'summarized', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["slug"],
                        source_map.get(item["source_name"]),
                        item["title"],
                        item["speaker"],
                        item["organization"],
                        item["url"],
                        item["media_type"],
                        item["region"],
                        cat_map.get(item["category_slug"]),
                        item["published_at"],
                        item["duration_seconds"],
                        item["read_time_minutes"],
                        item["tldr"],
                        item["summary_markdown"].strip(),
                        json.dumps(item["key_takeaways"]),
                        json.dumps(item["mental_models"]),
                        json.dumps(item["contrarian_takes"]),
                        json.dumps(item["notable_quotes"]),
                        json.dumps(item["chapters"]),
                        transcript_text,
                        json.dumps(segments),
                        json.dumps(item["tags"]),
                        item.get("is_featured_digest", 0),
                    ),
                )
            counts["entries"] = len(ENTRIES)

        entry_map = {
            r["slug"]: r["id"]
            for r in conn.execute("SELECT id, slug FROM entries").fetchall()
        }

        existing_notes = conn.execute("SELECT COUNT(*) FROM notes_highlights").fetchone()[0]
        if existing_notes == 0:
            for note in STARTER_NOTES:
                eid = entry_map.get(note["entry_slug"])
                if eid:
                    conn.execute(
                        """
                        INSERT INTO notes_highlights (
                            entry_id, highlight_text, note_text, timestamp_sec, tags_json
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            eid,
                            note["highlight_text"],
                            note["note_text"],
                            note["timestamp_sec"],
                            json.dumps(note["tags"]),
                        ),
                    )
                    counts["notes"] += 1

        existing_digest = conn.execute("SELECT COUNT(*) FROM daily_digests").fetchone()[0]
        if existing_digest == 0:
            featured = conn.execute(
                """
                SELECT id FROM entries
                WHERE is_featured_digest = 1
                ORDER BY published_at DESC, id ASC
                LIMIT 5
                """
            ).fetchall()
            featured_ids = [r["id"] for r in featured]
            if featured_ids:
                conn.execute(
                    """
                    INSERT INTO daily_digests (digest_date, title, overview, entry_ids_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "2026-12-08",
                        "Morning Knowledge Brief — India & Global Signal",
                        "4.9 hours of high-signal podcasts, Davos keynotes, and policy lectures distilled into a calm 25-minute read across manufacturing, geopolitics, grids, and AI.",
                        json.dumps(featured_ids),
                    ),
                )

    return counts


if __name__ == "__main__":
    result = seed_if_empty()
    print("Seed completed:", result)
