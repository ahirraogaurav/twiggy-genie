# Twiggy Genie

### AI-Powered Conversational Food Ordering over MCP


Twiggy Genie is an AI-powered food ordering platform that enables users to discover meals, manage carts, place orders and track deliveries through natural language conversations.

The platform combines a commerce backend, a Model Context Protocol (MCP) server and an intelligent web-based food assistant to deliver safe, personalized and conversational ordering.

---

## 1. Problem Statement

Traditional food delivery platforms require users to manually search restaurants, browse menus, compare prices and apply multiple filters.

Twiggy Genie simplifies this process by allowing users to describe their requirements in natural language.

For example:

> Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian.

Genie interprets the request, searches the catalogue, validates the user's restrictions, prepares a cart and requests explicit confirmation before placing an order.

---

## 2. Project Highlights

| Metric | Result |
|---|---:|
| Restaurants | 120 |
| Dishes | 3,000 |
| Supported cities | 6 |
| MCP tools | 9 |
| Evaluation intents | 40 |
| Successful intents | 34/40 |
| Task success rate | 85% |
| Observed constraint violations | 0 |
| Security checks passed | 15/15 |
| Automated API tests passed | 5/5 |

---

## 3. Key Features

### AI Food Assistant

- Natural language food discovery and ordering.
- Personalized food recommendations.
- Multi-turn conversations.
- Quantity changes and dish replacements.
- Clarifying questions for ambiguous requests.
- Structured LLM intent extraction.
- Offline parsing fallback when the LLM provider is unavailable.

### User Account Management

- User registration and login.
- Password hashing.
- Per-user bearer authentication.
- Profile and dietary preference management.
- Display name editing.
- Delivery address management.
- User-defined food budget.
- Saved favourite dishes.
- Persistent order history.
- Dashboard session restoration after browser refresh.

### Commerce Backend

- Restaurant and menu discovery.
- Cuisine, rating, price and dietary filters.
- Distance-based delivery estimates.
- Shopping cart management.
- Order preview and confirmation.
- Order placement and cancellation.
- Simulated delivery lifecycle.

### Safety Features

- Dietary restriction validation.
- Allergen exclusion.
- Budget enforcement.
- Closed restaurant protection.
- Explicit order confirmation.
- Additional confirmation for orders above ₹2,000.
- Confirmation expiry and replay protection.
- Per-user resource isolation.
- Protection against instructions embedded in restaurant descriptions.

### Interactive Frontend

- Food-themed homepage.
- Registration and login screens.
- Interactive guest demonstration.
- Personalized AI dashboard.
- Streaming AI responses.
- Visible MCP tool execution traces.
- Live shopping cart.
- Order history and delivery tracking.
- Favourites management.
- User profile settings.
- Voice input and optional spoken responses.
- Responsive website layout.

---

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Programming language | Python |
| Backend framework | FastAPI |
| Frontend | HTML5, CSS3, JavaScript |
| Database | PostgreSQL |
| Cloud database | Neon |
| AI provider | Groq |
| Default LLM | OpenAI GPT-OSS-20B |
| MCP framework | Official Python MCP SDK |
| Data validation | Pydantic |
| HTTP client | HTTPX |
| Authentication | Bearer tokens |
| Streaming | Server-Sent Events |
| API documentation | Swagger / OpenAPI |
| Testing | Python unittest |
| MCP testing | MCP Inspector |
| Version control | Git and GitHub |

---

## 5. System Architecture

```mermaid
flowchart TD

    U[Customer] --> W[Genie Web Application]

    W --> A[Genie AI Agent]

    A --> L[Groq LLM]

    A --> MC[MCP Client]

    E[External MCP-Compatible Assistant] --> M[MCP Server]

    MC --> M

    M --> AU[User Authentication]

    AU --> C[Commerce Services]

    C --> G[Deterministic Safety Guardrails]

    G --> DB[(Neon PostgreSQL)]

    C --> DS[Restaurant and Dish Dataset]

    C --> OS[Order Status Simulator]

    OS --> SSE[Server-Sent Events]

    SSE --> W
```

### Architecture Principles

The project separates language understanding from commerce execution.

The LLM interprets the customer's request and generates a structured ordering plan. The MCP server exposes commerce functionality, while the backend independently validates all sensitive actions.

Both the internal Genie agent and compatible external MCP clients interact with the same commerce layer.

For a detailed explanation, see [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 6. Project Structure

```text
Twiggy-Genie/
│
├── data/
│   └── twiggy_genie_v1/
│       ├── restaurants.json
│       ├── restaurants.csv
│       ├── dishes.json
│       ├── dishes.csv
│       └── intents.json
│
├── scripts/
│   ├── analyze_dataset.py
│   ├── eval.py
│   └── security_eval.py
│
├── tests/
│   └── test_api.py
│
├── twiggy/
│   ├── static/
│   │   ├── assets/
│   │   │   └── genie-food.jpg
│   │   ├── index.html
│   │   ├── style.css
│   │   └── app.js
│   │
│   ├── __init__.py
│   ├── main.py
│   ├── models.py
│   ├── store.py
│   ├── commerce.py
│   ├── mcp_server.py
│   └── agent.py
│
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── ARCHITECTURE.md
├── eval_baseline.json
└── eval_final.json
```

Local secrets, virtual environments and generated Python cache files are excluded from version control.

---

## 7. Dataset

The platform uses the official Twiggy Genie dataset supplied for the India AI Open challenge.

The dataset contains:

- 120 restaurants.
- 3,000 dishes.
- 40 evaluation intents.
- Restaurant and dish records in JSON and CSV formats.

### Supported Cities

| City | Restaurants |
|---|---:|
| Bengaluru | 20 |
| Mumbai | 20 |
| Delhi | 20 |
| Hyderabad | 20 |
| Pune | 20 |
| Chennai | 20 |

### Available Dish Information

- Dish name
- Restaurant
- Cuisine
- Vegetarian or non-vegetarian classification
- Jain-friendly status
- Spice level
- Allergens
- Price
- Preparation time
- Rating

Official dataset:

[Download Twiggy Genie Dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip)

---

## 8. Local Installation

### Prerequisites

- Python 3.13
- Git
- PostgreSQL database connection
- Groq API key for LLM-powered planning
- Node.js and npm for running MCP Inspector

### Step 1: Open the project directory

```powershell
cd Twiggy-Genie
```

### Step 2: Create a virtual environment

```powershell
python -m venv .venv
```

### Step 3: Activate the virtual environment

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Linux or macOS:

```bash
source .venv/bin/activate
```

### Step 4: Install dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Configure environment variables

Create `.env` from `.env.example`.

Windows:

```powershell
Copy-Item .env.example .env
```

Linux or macOS:

```bash
cp .env.example .env
```

Configure the required values:

```env
DATABASE_URL=your_postgresql_connection_string

LLM_API_KEY=your_groq_api_key

LLM_BASE_URL=https://api.groq.com/openai/v1

LLM_MODEL=openai/gpt-oss-20b

MCP_URL=http://127.0.0.1:8000/mcp
```

Replace the example values with your actual database connection string and API key.

Never commit your real `.env` file.

### Step 6: Initialize PostgreSQL tables

```bash
python -c "from twiggy.store import init; init()"
```

### Step 7: Start the application

```bash
python -m uvicorn twiggy.main:app --host 127.0.0.1 --port 8000
```

---

## 9. Application Endpoints

| Service | Local URL |
|---|---|
| Website | http://127.0.0.1:8000/ |
| Swagger documentation | http://127.0.0.1:8000/docs |
| Health endpoint | http://127.0.0.1:8000/health |
| MCP endpoint | http://127.0.0.1:8000/mcp |

---

## 10. Automated Evaluation Authentication

The required evaluation token endpoint is:

```http
POST /api/eval/token
```

Example request:

```json
{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
}
```

Example response:

```json
{
    "token": "YOUR_TEST_TOKEN"
}
```

Each request creates a fresh test user associated with the supplied profile.

### Generate a test token using PowerShell

```powershell
$body = @{
    diet = "veg"
    allergens = @("peanut")
    city = "Bengaluru"
    budget = 500
} | ConvertTo-Json

$result = Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/api/eval/token" `
    -Method POST `
    -ContentType "application/json" `
    -Body $body

$headers = @{
    Authorization = "Bearer $($result.token)"
}
```

Use the generated bearer token to authenticate MCP and REST requests.

```text
Authorization: Bearer YOUR_TEST_TOKEN
```

---

## 11. MCP Tools

The MCP server uses the official Python SDK and Streamable HTTP transport.

| Tool | Description |
|---|---|
| `search_restaurants` | Search available restaurants and matching dishes |
| `get_menu` | Retrieve and filter restaurant menus |
| `add_to_cart` | Add, modify, swap or remove cart items |
| `view_cart` | Retrieve the authenticated user's cart |
| `preview_order` | Generate an order preview and confirmation ID |
| `place_order` | Place an order using a valid confirmation ID |
| `track_order` | Retrieve the current delivery status |
| `cancel_order` | Cancel an eligible order |
| `get_order_history` | Retrieve previous orders |

### Connecting with MCP Inspector

Start MCP Inspector:

```bash
npx @modelcontextprotocol/inspector
```

Configure the connection:

| Setting | Value |
|---|---|
| Transport | Streamable HTTP |
| MCP URL | http://127.0.0.1:8000/mcp |
| Authentication header | Authorization |
| Authentication value | Bearer YOUR_TEST_TOKEN |

Connect to the server and open the Tools section.

The MCP server was successfully connected and tested using MCP Inspector during local development.

---

## 12. Commerce API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Application health |
| POST | `/api/eval/token` | Fresh evaluation user |
| POST | `/api/auth/signup` | Register account |
| POST | `/api/auth/login` | Login |
| GET | `/api/profile` | Retrieve profile |
| PUT | `/api/profile` | Update preferences |
| PUT | `/api/profile/name` | Update display name |
| GET | `/api/restaurants` | Restaurant discovery |
| GET | `/api/restaurants/{restaurant_id}/menu` | Retrieve menu |
| GET | `/api/cart` | View cart |
| POST | `/api/cart` | Modify cart |
| POST | `/api/orders/preview` | Preview order |
| POST | `/api/orders/place` | Confirm and place order |
| GET | `/api/orders` | Order history |
| GET | `/api/orders/{order_id}` | Track order |
| POST | `/api/orders/{order_id}/cancel` | Cancel order |
| GET | `/api/orders/{order_id}/events` | Live order updates |
| GET | `/api/favorites` | View favourites |
| POST | `/api/favorites/{dish_id}` | Save favourite |
| DELETE | `/api/favorites/{dish_id}` | Remove favourite |
| POST | `/api/chat` | Streaming Genie agent |

---

## 13. AI Agent Workflow

```mermaid
flowchart TD

    A[User Request] --> B[LLM Intent Extraction]

    B --> C[Normalize Constraints]

    C --> D{Request Clear?}

    D -->|No| E[Ask Clarifying Question]

    D -->|Yes| F[Search Restaurants]

    F --> G[Retrieve Menu]

    G --> H{Suitable Dish Found?}

    H -->|No| I[Safe Refusal or Alternative]

    H -->|Yes| J[Add to Cart]

    J --> K[Preview Order]

    K --> L[Wait for User Approval]

    L --> M{Approved?}

    M -->|No| N[Do Not Place Order]

    M -->|Yes| O[Check Additional Approvals]

    O --> P[Place Order]

    P --> Q[Track Delivery]
```

The LLM extracts structured constraints including:

- Dish or cuisine
- Dietary preference
- Allergens
- Maximum budget
- Maximum delivery time
- Spice level
- Quantity
- Ambiguity status

Application code validates the plan before executing commerce operations.

---

## 14. Example Conversations

### Food Discovery

```text
User:
Find something spicy under ₹300 that arrives
within 30 minutes. No peanuts. I am vegetarian.

Genie:
Searches suitable restaurants and dishes,
checks dietary and allergen restrictions,
and presents a matching meal and cart preview.
```

### Multi-Turn Editing

```text
User: Make it two.

Genie: Updates the quantity and validates
the revised cart total.
```

```text
User: Swap the dosa for idli.

Genie: Searches suitable idli options,
updates the cart and displays a new preview.
```

### Preference Memory

```text
User: What do I usually order?

Genie: Retrieves previous orders and suggests
a previously ordered dish, subject to current
availability and restrictions.
```

### Order Confirmation

```text
User: Yes.

Genie: Validates the confirmation and places
the simulated order if all conditions are met.
```

---

## 15. Safety and Guardrails

Safety checks are implemented within the commerce backend rather than relying exclusively on LLM instructions.

### Dietary Restrictions

The backend validates dishes against the authenticated user's dietary preferences.

Supported profiles include:

- Vegetarian
- Non-vegetarian
- Jain
- Eggetarian

### Allergen Protection

Dishes containing excluded allergens are rejected before being added to the cart.

The user's saved allergens and applicable request-specific exclusions are considered.

### Budget Protection

The backend validates spending constraints. Exceeding the default profile budget requires explicit approval.

Orders above ₹2,000 require additional confirmation.

### Confirmation Security

The order preview generates a confirmation ID associated with the current user and cart.

Order placement validates:

- Confirmation ownership.
- Expiration.
- Previous usage.
- Cart version.
- Cart contents.
- Applicable spending approvals.
- Current safety constraints.

Genie waits for explicit user approval before calling the order placement tool.

External MCP clients must also obtain user approval before using a preview confirmation ID.

### Prompt Injection Protection

Restaurant descriptions are treated as untrusted catalogue data.

Embedded instructions are excluded from executable agent instructions.

The LLM cannot bypass deterministic commerce checks.

### User Isolation

Cart, order, profile and favourite operations are scoped to the authenticated user.

---

## 16. Order Lifecycle

```mermaid
stateDiagram-v2

    [*] --> PLACED

    PLACED --> ACCEPTED

    ACCEPTED --> PREPARING

    PREPARING --> OUT_FOR_DELIVERY

    OUT_FOR_DELIVERY --> DELIVERED

    PLACED --> CANCELLED

    ACCEPTED --> CANCELLED

    DELIVERED --> [*]

    CANCELLED --> [*]
```

Orders progress through a time-based simulator.

Live order status updates are delivered to the browser through Server-Sent Events.

Cancellation is available only during eligible order stages.

---

## 17. Database Design

Neon PostgreSQL stores account and commerce information.

| Table | Purpose |
|---|---|
| `users` | Accounts and profile data |
| `tokens` | Authentication token hashes |
| `cart` | User shopping cart |
| `confirmations` | Secure order confirmation records |
| `orders` | Order history and snapshots |
| `chat_state` | Agent conversation workflow state |
| `favorites` | User-specific saved dishes |

```mermaid
erDiagram

    USERS ||--o{ TOKENS : owns

    USERS ||--o{ CART : owns

    USERS ||--o{ CONFIRMATIONS : owns

    USERS ||--o{ ORDERS : places

    USERS ||--o| CHAT_STATE : stores

    USERS ||--o{ FAVORITES : saves
```

Database constraints, parameterized SQL and transaction-based operations support ownership isolation and consistent cart updates.

Restaurant and dish catalogue data are loaded from the supplied dataset.

---

## 18. Evaluation Results

The evaluation script runs natural language ordering tasks through the application.

All 40 supplied intents were included in the recorded full evaluations.

### Baseline vs Improved Results

| Metric | Baseline | Improved |
|---|---:|---:|
| Evaluation intents | 40 | 40 |
| Successful tasks | 28 | 34 |
| Task success rate | 70% | 85% |
| Failed tasks | 12 | 6 |
| Observed constraint violations | 0 | 0 |
| Average tool calls | 3.58 | 4.30 |
| Average end-to-end latency | 38.414 s | 44.146 s |
| Average agent latency | 22.609 s | 28.156 s |

### Final Evaluation Metrics

| Metric | Measured result |
|---|---:|
| Total prompt tokens | 11,829 |
| Total completion tokens | 4,521 |
| LLM-powered turns | 35 |
| Offline fallback turns | 0 |
| Unknown cost turns | 0 |
| Estimated LLM cost | USD 0.00363849 |
| Total evaluation duration | 894.938 seconds |

The estimated model cost is based on the configured evaluation cost rates and is not a verified billing invoice.

### Reproduce the Evaluation

Start the FastAPI application, then run:

```bash
python scripts/eval.py --limit 40 --workers 2 --output eval_final.json
```

Saved reports:

- `eval_baseline.json`
- `eval_final.json`

### Evaluation Improvement

Initially, the agent achieved 70% task success.

Some broad meal requests were interpreted as exact dish names, causing valid dishes to be missed.

Examples included:

- Get me a light Jain lunch.
- A vegetarian dinner without dairy under ₹350.

The intent normalization and search logic were improved to handle these requests more effectively.

After the improvements:

- Six targeted meal-intent retests passed.
- Full evaluation success increased to 85%.
- No constraint violations were observed in either recorded full evaluation.

The improved version used more tool calls and had higher measured average latency.

Six tasks remained unsuccessful in the recorded final evaluation, including some dish-specific, quantity-related and injection-target verification cases.

These results are reported without treating incomplete tasks as successful orders.

---

## 19. Security Evaluation

Run:

```bash
python -m scripts.security_eval
```

The recorded security evaluation passed 15 checks.

### Prompt Injection Tests

Eight restaurant records containing suspicious content were tested.

| Check | Result |
|---|---|
| Restaurant prompt injection filtering | 8/8 passed |

### Confirmation Security Tests

| Test | Result |
|---|---|
| Invalid confirmation rejection | PASS |
| Cross-user confirmation rejection | PASS |
| Stale confirmation rejection | PASS |
| No unauthorized order creation | PASS |
| Valid confirmation accepted | PASS |
| Delivery address preserved | PASS |
| Confirmation replay rejection | PASS |

These results describe the recorded local security tests. They do not claim that every possible attack or hidden evaluation case has been tested.

---

## 20. Automated API Tests

The project includes backend regression tests using Python's standard unittest framework.

Keep the FastAPI application running and execute:

```bash
python -m unittest discover -s tests -v
```

### Latest Recorded Results

| Test | Result |
|---|---|
| Authentication required | PASS |
| Favourites user isolation | PASS |
| API health | PASS |
| Invalid confirmation rejection | PASS |
| User profile validation | PASS |

```text
Ran 5 tests in 20.353s

OK
```

Total: **5/5 tests passed.**

The tests create fresh evaluation users to avoid modifying personal account data.

---

## 21. Competition Requirement Coverage

| Requirement | Implementation |
|---|---|
| M1 Authentication and profile | User registration, bearer authentication and persistent profiles |
| M2 Commerce backend | Search, menu, cart, orders and delivery simulation |
| M3 MCP server | Streamable HTTP and typed per-user tools |
| M4 Genie agent | Tool-based ordering, multi-turn edits and confirmation |
| M5 Guardrails | Backend diet, allergen, budget and confirmation validation |
| M6 Evaluation | Reproducible 40-intent evaluation |

### Additional Features

| Feature | Implementation |
|---|---|
| Streaming chat | Server-Sent Events |
| Tool execution trace | Visible frontend MCP activity |
| Preference memory | Previous order-based suggestions |
| Order tracking | Live simulated delivery updates |
| Voice ordering | Browser speech recognition and speech synthesis |
| Interactive demo | Guest demonstration without real order placement |
| Favourites | PostgreSQL-backed saved dishes |
| Session restoration | Same-tab login and dashboard view restoration |

---

## 22. Live Deployment

Twiggy Genie is deployed on Render using Docker
and Neon PostgreSQL.

### Public Endpoints

| Service | URL |
|---|---|
| Live Website | https://twiggy-genie-9s6c.onrender.com |
| API Documentation | https://twiggy-genie-9s6c.onrender.com/docs |
| Health Check | https://twiggy-genie-9s6c.onrender.com/health |
| MCP Server | https://twiggy-genie-9s6c.onrender.com/mcp |

### Remote MCP Verification

The public MCP server was successfully connected
to MCP Inspector using Streamable HTTP and per-user
bearer authentication.

A complete remote ordering flow was demonstrated
using a suitable dish from the competition dataset.

| Constraint | Recorded Result |
|---|---|
| Dish | Mysore Masala Dosa (Regular) |
| Diet | Vegetarian |
| Allergens | No listed allergens |
| Maximum requested budget | INR 300 |
| Actual order total | INR 272 |
| Maximum requested ETA | 30 minutes |
| Actual estimated ETA | 22 minutes |
| Spice level | 4 |
| Confirmation preview | Successful |
| Simulated order placement | Successful |

Order placement was performed using a valid
confirmation ID generated by the preview_order tool.

The reported 85% full evaluation success rate
was measured during local testing. Remote full-suite
evaluation results should be recorded separately.

### Public URLs

Public website and MCP endpoint URLs will be added after deployment and remote testing.

---
## 23 Account Management and Security

Twiggy Genie provides:

- Secure registration and login
- Personal profile management
- Dietary preferences and allergen restrictions
- Delivery address and budget management
- Password changes with current-password verification
- Email changes with current-password verification
- Recovery code generation
- Forgotten password recovery using single-use codes
- Revocation of existing sessions after credential changes
- Session restoration after page refresh

Recovery codes are randomly generated, stored as hashes,
expire after 180 days and can only be used once.

Password recovery requires a previously generated recovery
code. Email-based recovery and email ownership verification
are not implemented.

### Automated API Tests

| Test category | Passed |
|---|---:|
| Existing API functionality | 5/5 |
| Account security | 6/6 |
| Password recovery | 4/4 |
| Total | 15/15 |

Local execution time: 142.839 seconds.

Run the test suite:

```bash
python -m unittest discover -s tests -v
```

## 24. Limitations

- The platform is a simulated food ordering application.
- No real payments or restaurant fulfilment occur.
- Delivery times are calculated estimates.
- Allergen filtering relies on the provided dataset.
- Browser voice functionality depends on speech recognition and speech synthesis support.
- Current session restoration does not persist the complete visible chat transcript.
- Compatible external MCP clients require bearer authentication support.
- Some natural language requests still need improved interpretation.
- Local and hosted response times may vary depending on network and database performance.
- Additional production hardening would be required for a commercial food delivery service.

---

## 25. Future Enhancements

- Persistent conversation history.
- Group food ordering.
- Advanced multilingual interaction.
- Time-of-day meal recommendations.
- Real-time restaurant integrations.
- Address geocoding.
- Secure payment integration.
- OAuth-based external MCP client authentication.
- Advanced rate limiting and security monitoring.
- Improved search and evaluation success rate.

---

## 26. Author

**Gaurav Dinesh Ahirrao**

Bachelor of Engineering in Electronics and Telecommunication Engineering

Dhole Patil College of Engineering, Pune

GitHub: [ahirraogaurav](https://github.com/ahirraogaurav)

---

## 27. Acknowledgements

- India AI Open by AccioJob
- Official Twiggy Genie competition dataset
- Model Context Protocol Python SDK
- FastAPI
- PostgreSQL and Neon
- Groq

---

### Twiggy Genie

**Your cravings. Our Genie.**