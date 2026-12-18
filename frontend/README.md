# InvestorLens Frontend

The Next.js App Router web application for InvestorLens 2.0, providing Clerk-authenticated access to the Financial Research Workspace.

---

## Tech Stack

- **Framework:** Next.js 16.4 (`App Router`, `cacheComponents`, `partialPrefetching`)
- **UI & Styling:** React 19, TypeScript, Tailwind CSS v4, shadcn/ui (`@base-ui/react`), `lucide-react`
- **Authentication:** Clerk (`@clerk/nextjs`)

---

## Key Routes & Structure

```text
frontend/src/
├── app/
│   ├── layout.tsx                   # Root layout with ClerkProvider & Google fonts
│   ├── page.tsx                     # Landing page with conditional Sign In / Sign Up / Dashboard controls
│   ├── dashboard/
│   │   ├── page.tsx                 # Protected Financial Research Workspace overview
│   │   ├── reports/page.tsx         # PDF upload & report management page
│   │   └── chat/page.tsx            # AI Analyst conversation & citation-backed chat UI
│   ├── sign-in/[[...sign-in]]/      # Clerk SignIn route
│   └── sign-up/[[...sign-up]]/      # Clerk SignUp route
├── components/
│   ├── dashboard/                   # Sidebar, header, metric cards, recent reports, insights
│   └── ui/                          # Reusable shadcn/ui primitives
├── lib/
│   ├── api.ts                       # Authenticated fetch wrapper for FastAPI backend
│   ├── chat-api.ts                  # Documents, conversations & chat messages API client
│   └── dashboard-api.ts             # Dashboard metrics, KPIs & financial analysis API client
└── proxy.ts                         # Clerk middleware protecting /dashboard routes
```

---

## Setup & Development

1. Configure `frontend/.env.local` with your Clerk keys (`NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`) and `NEXT_PUBLIC_API_URL=http://localhost:8000`.
2. Install dependencies and start the development server:

```bash
npm install
npm run dev
```

3. Lint and build:

```bash
npm run lint
npm run build
```
