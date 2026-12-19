"use client"

import { Search, Menu } from "lucide-react"
import { UserButton, useUser } from "@clerk/nextjs"

interface DashboardHeaderProps {
  onToggleSidebar?: () => void
  title?: string
}

export function DashboardHeader({
  onToggleSidebar,
  title = "Overview",
}: DashboardHeaderProps) {
  const { isLoaded, user } = useUser()

  const displayName =
    user?.fullName || user?.primaryEmailAddress?.emailAddress || "Account"

  return (
    <header className="sticky top-0 z-10 flex h-14 w-full shrink-0 items-center justify-between border-b border-border bg-card/95 px-4 backdrop-blur-xs sm:px-6">
      <div className="flex items-center gap-2.5">
        {onToggleSidebar && (
          <button
            type="button"
            onClick={onToggleSidebar}
            aria-label="Toggle navigation"
            className="flex size-8 items-center justify-center rounded-md border border-border bg-background text-muted-foreground hover:bg-muted/50 hover:text-foreground md:hidden"
          >
            <Menu className="size-4" />
          </button>
        )}

        <h1 className="text-sm font-semibold tracking-tight text-foreground">
          {title}
        </h1>
      </div>

      <div className="mx-4 hidden max-w-sm flex-1 md:block">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            type="search"
            placeholder="Search reports, companies..."
            className="h-8 w-full rounded-md border border-border bg-muted/20 pl-8 pr-3 text-xs text-foreground placeholder:text-muted-foreground focus:border-foreground/40 focus:bg-background focus:outline-hidden"
          />
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        {isLoaded && user && (
          <>
            <span className="hidden text-xs font-medium text-muted-foreground sm:inline">
              {displayName}
            </span>
            <UserButton
              appearance={{
                elements: {
                  userButtonAvatarBox: "size-7",
                },
              }}
            />
          </>
        )}
      </div>
    </header>
  )
}
