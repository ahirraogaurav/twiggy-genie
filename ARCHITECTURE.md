# Twiggy Genie - System Architecture

## 1. System Overview

Twiggy Genie is an AI-powered food ordering platform
built around the Model Context Protocol (MCP).

The system separates natural language understanding
from commerce operations and safety validation.

It consists of three main components:

1. Twiggy Commerce Backend
2. Twiggy MCP Server
3. Genie AI Agent and Web Application

## 2. High-Level Architecture

```mermaid
flowchart TD

    U[Customer] --> W[Genie Web Interface]

    W --> A[Genie AI Agent]

    A --> L[Groq LLM]

    A --> MC[MCP Client]

    E[External MCP-Compatible Assistant] --> M[MCP Server]

    MC --> M

    M --> AU[Bearer Authentication]

    AU --> C[Commerce Services]

    C --> G[Deterministic Guardrails]

    G --> DB[(Neon PostgreSQL)]

    C --> DS[Restaurant and Dish Dataset]

    C --> OS[Order Status Simulator]

    OS --> SSE[Server-Sent Events]

    SSE --> W
```

The external MCP client and the internal Genie agent
use the same MCP tools and commerce validation rules.

## 3. Project Structure

```text
Twiggy-Genie/
|
|-- twiggy/
|   |-- main.py
|   |-- models.py
|   |-- store.py
|   |-- commerce.py
|   |-- mcp_server.py
|   |-- agent.py
|   |
|   |-- static/
|       |-- index.html
|       |-- style.css
|       |-- app.js
|       |-- assets/
|
|-- data/
|
|-- scripts/
|   |-- analyze_dataset.py
|   |-- eval.py
|   |-- security_eval.py
|
|-- README.md
|-- ARCHITECTURE.md
|-- requirements.txt
|-- eval_baseline.json
|-- eval_final.json
|-- .env
|-- .gitignore
```

The `.env` file is local configuration and must not
be committed to the public repository.

## 4. Component Responsibilities

### main.py

FastAPI application entry point.

Responsibilities:

- API route registration
- Authentication
- Profile management
- Chat streaming
- Static frontend serving
- MCP server integration
- Order tracking events

### models.py

Defines structured data models using Pydantic.

Responsibilities:

- Request validation
- Response validation
- User profiles
- Cart operations
- Order models
- Search parameters

### store.py

PostgreSQL persistence layer.

Responsibilities:

- Database connections
- Table initialization
- Password hashing
- Bearer token management
- Transaction management
- Cart and order persistence
- Conversation state
- User ownership enforcement

### commerce.py

Core business logic.

Responsibilities:

- Restaurant discovery
- Menu filtering
- Delivery ETA calculation
- Dietary validation
- Allergen validation
- Budget validation
- Cart management
- Order confirmation
- Order creation and cancellation

### mcp_server.py

Exposes commerce operations as typed MCP tools.

The server uses Streamable HTTP and per-user
bearer authentication.

### agent.py

Natural language interpretation and workflow orchestration.

The agent converts user requests into structured
plans and executes the appropriate MCP tools.

### Frontend

The frontend uses HTML, CSS and JavaScript.

It handles:

- Registration and login
- Streaming chat
- Tool execution traces
- Live cart rendering
- Order history
- Profile management
- Favourites
- Voice interaction
- Session restoration

## 5. Database Architecture

```mermaid
erDiagram

    USERS ||--o{ TOKENS : owns
    USERS ||--o{ CART : owns
    USERS ||--o{ CONFIRMATIONS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o| CHAT_STATE : stores
    USERS ||--o{ FAVORITES : saves
```

### users

Stores account information, hashed passwords,
user profiles and the current cart version.

### tokens

Stores bearer token hashes with expiration times
and the associated user ID.

### cart

Stores dish IDs and quantities for each user.

### confirmations

Stores:

- Confirmation ID
- Associated user
- Cart version
- Cart digest
- Expiration time
- Used status

### orders

Stores order snapshots and creation timestamps.

Snapshots preserve the order's items, total amount,
delivery estimate and delivery address.

### chat_state

Stores conversation workflow state, including pending
decisions and applicable ordering constraints.

### favorites

Associates saved dish IDs with authenticated users.

Restaurant and dish catalogue information is loaded
from the provided dataset rather than being duplicated
into every user's database records.

## 6. Authentication and User Isolation

Every authenticated request carries a bearer token.

The backend resolves the token to its owner and
uses the authenticated user ID for database operations.

The client cannot choose another user's identity
when accessing their cart or orders.

Sensitive database operations use parameterized SQL.

User-specific write transactions lock the relevant
user record to reduce conflicting cart updates.

Passwords and stored authentication tokens are
protected using hashing.

## 7. MCP Server Architecture

The server exposes its tools at:

/mcp

Available tools:

- search_restaurants
- get_menu
- add_to_cart
- view_cart
- preview_order
- place_order
- track_order
- cancel_order
- get_order_history

MCP tools use typed input and output structures.

The MCP server delegates commerce operations to
the existing commerce service instead of maintaining
a separate order system.

## 8. AI Agent Ordering Workflow

```mermaid
flowchart TD

    A[User Message] --> B[LLM Intent Extraction]

    B --> C[Normalize Structured Constraints]

    C --> D{Ambiguous Request?}

    D -->|Yes| E[Ask Clarifying Question]

    D -->|No| F[Search Restaurants]

    F --> G[Retrieve Menu]

    G --> H{Suitable Dish Available?}

    H -->|No| I[Safe Refusal or Alternative]

    H -->|Yes| J[Add to Cart]

    J --> K[Preview Order]

    K --> L[Request User Confirmation]

    L --> M{Explicit Approval?}

    M -->|No| N[Do Not Place Order]

    M -->|Yes| O{Total Above INR 2000?}

    O -->|Yes| P[Additional Confirmation]

    O -->|No| Q[Place Order]

    P -->|Approved| Q

    Q --> R[Track Order]
```

The LLM interprets language, while deterministic
application code controls commerce actions.

The agent uses an offline structured parsing fallback
when the LLM provider is unavailable.

## 9. Intent Normalization

Natural language requests are converted into structured
constraints such as:

- Dish query
- Cuisine
- Dietary preference
- Allergens
- Maximum spending limit
- Maximum delivery time
- Spice level
- Quantity
- Ambiguity status

Example:

```json
{
    "diet": "veg",
    "allergens": ["peanut"],
    "max_total": 300,
    "max_eta": 30,
    "min_spice": 4,
    "quantity": 1
}
```

Normalization helps correct differences such as
"peanuts" versus the dataset value "peanut".

The search and cart operations enforce both the
authenticated profile and applicable request constraints.

## 10. Delivery ETA Calculation

Delivery ETA combines preparation time and
estimated distance-based travel time.

The restaurant coordinates are compared with
the user's coordinates using geographical distance.

When user coordinates are unavailable, an appropriate
city-centre reference is used.

The returned ETA is an estimate, not a guarantee
of real-world delivery performance.

## 11. Confirmation Security

Order placement is protected by confirmation IDs.

```mermaid
sequenceDiagram

    participant U as User
    participant A as Genie Agent
    participant M as MCP Server
    participant C as Commerce Backend
    participant D as PostgreSQL

    U->>A: Order food
    A->>M: add_to_cart
    M->>C: Validate and update cart
    C->>D: Save cart
    A->>M: preview_order
    M->>C: Generate confirmation
    C->>D: Save confirmation record
    C-->>A: Cart preview and confirmation ID
    A-->>U: Review total and confirm
    U->>A: Yes
    A->>M: place_order with confirmation ID
    M->>C: Validate confirmation
    C->>D: Atomically create order
    C-->>A: Order ID
    A-->>U: Order successfully placed
```

Before creating an order, the commerce layer checks:

1. Confirmation ID exists.
2. Confirmation belongs to the authenticated user.
3. Confirmation has not expired.
4. Confirmation has not already been used.
5. Cart version and contents match the preview.
6. Cart items still satisfy safety constraints.
7. Required spending approvals are present.

Changing the cart invalidates previous confirmations.

Genie waits for an explicit user reply before
requesting order placement.

External MCP clients must also present the preview
and obtain human approval before using the confirmation.

A confirmation ID is not, by itself, independent
proof that a human approved the order.

## 12. Safety Guardrails

### Dietary Protection

Vegetarian, Jain and eggetarian restrictions are
validated against the dish metadata.

### Allergen Protection

Dish allergens are checked against the user's
stored restrictions and applicable request constraints.

### Budget Protection

Explicit spending limits are enforced.

Exceeding the default profile budget requires
approval rather than silently increasing spending.

### High-Value Orders

Orders above INR 2,000 require additional confirmation.

### Prompt Injection Protection

Restaurant descriptions are untrusted data.

Instructions embedded inside catalogue descriptions
are excluded from executable agent instructions.

The LLM cannot disable backend safety validation.

## 13. Multi-Turn Conversation

The agent supports requests such as:

- Make it two.
- Swap the dosa for idli.
- Order my usual.
- Track my order.
- Cancel my last order.

Conversation state connects follow-up requests
with relevant existing cart and order information.

Cart modifications require a fresh order preview
before the updated order can be placed.

## 14. Order Lifecycle Simulator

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

Order progress is simulated using time-based
status transitions.

Cancellation is restricted once preparation begins.

The frontend receives order updates through
Server-Sent Events.

## 15. Streaming Chat

The backend streams structured events to the frontend.

Event types include:

- tool
- tool_result
- cart
- delta
- answer
- done

The frontend renders text updates, MCP activity,
cart updates and confirmation actions separately.

This improves visibility into AI tool execution.

## 16. Evaluation Strategy

The evaluation script tests the application against
the 40 supplied user intents.

Metrics include:

- Task success
- Constraint violations
- Average tool calls
- End-to-end latency
- Estimated model cost

Results:

- Baseline task success: 70%
- Improved task success: 85%
- Successful intents: 34 out of 40
- Observed constraint violations: 0
- Recorded security checks passed: 15

The separate security evaluation checks prompt
injection filtering and confirmation misuse.

## 17. Design Decisions

### Why FastAPI?

FastAPI provides request validation, asynchronous
API support and automatically generated documentation.

### Why PostgreSQL?

PostgreSQL supports persistent user data,
transactions, relationships and JSONB storage.

### Why MCP?

MCP provides a structured interface for compatible
AI assistants to discover and execute commerce tools.

### Why separate AI planning from execution?

LLM-generated decisions can be incorrect.

Separating planning from deterministic execution
allows the commerce backend to reject unsafe actions.

## 18. Deployment Architecture

```mermaid
flowchart TD

    G[GitHub Repository] --> R[Render Docker Web Service]

    U[Customer Browser] --> R

    M[External MCP Client] --> R

    R --> N[(Neon PostgreSQL)]

    R --> L[Groq LLM API]
```

The FastAPI application is hosted on Render
as a Docker-based web service.

Production website:

https://twiggy-genie-9s6c.onrender.com

Production MCP endpoint:

https://twiggy-genie-9s6c.onrender.com/mcp

The deployment uses environment variables for database
credentials and LLM provider configuration.

The MCP transport allows the production Render hostname
and retains DNS rebinding protection.

Remote MCP connection, order preview and simulated
order placement have been successfully demonstrated.

## 19. Account Recovery Architecture

The account recovery system uses FastAPI and PostgreSQL
without requiring an external email service.

### Recovery database tables

- recovery_codes: stores hashed recovery codes,
  user IDs, creation times and expiration times.
- recovery_attempts: stores recovery request rate limits.

### Recovery APIs

| Method | Endpoint |
|---|---|
| PUT | /api/auth/change-password |
| PUT | /api/auth/change-email |
| POST | /api/auth/recovery-code |
| POST | /api/auth/reset-password |

Recovery codes are single-use and consumed within
a database transaction.

Successful password resets revoke existing bearer tokens.
Generating a replacement recovery code invalidates
the previous code.

Email ownership verification is outside the current
prototype scope.

## 20. Limitations and Future Improvements

- No real payments or restaurant fulfilment.
- Delivery ETA is simulated.
- External clients require compatible bearer authentication.
- Although backend checks are implemented, actual
  ingredient and cross-contamination verification
  is outside the supplied dataset.
- Current browser session restoration does not
  persist the visible chat transcript.
- Additional evaluation failures require investigation.
- Production deployment would benefit from stronger
  rate limiting, monitoring, audit logging and
  long-term session management.

## Conclusion

Twiggy Genie demonstrates how an AI-powered food
ordering system can combine MCP interoperability,
structured natural language understanding,
persistent commerce data and deterministic
safety controls in a shared architecture.