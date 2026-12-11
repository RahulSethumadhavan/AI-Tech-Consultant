"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  LayoutDashboard,
  BookOpen,
  Mail,
  FileText,
  BarChart3,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Bell,
  ShieldCheck,
  LogOut,
  KeyRound,
  Activity,
  ChevronRight,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { apiClient } from "@/lib/api";
import { useAuth } from "@/components/providers/AppProviders";
import { Badge, Button, Dialog, Input, Tooltip, useToast } from "@/components/ui";

interface NavItem {
  href: string;
  label: string;
  description: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/",
    label: "Dashboard",
    description: "Operations overview and provider telemetry",
    icon: LayoutDashboard,
  },
  {
    href: "/knowledge",
    label: "Knowledge Brain",
    description: "Grounded RAG workspace with page citations",
    icon: BookOpen,
  },
  {
    href: "/emails",
    label: "Email Assistant",
    description: "Triage, classification, and human-approved drafts",
    icon: Mail,
  },
  {
    href: "/scope",
    label: "Meeting & Scope",
    description: "Transcript requirements, estimates, and baselines",
    icon: FileText,
  },
  {
    href: "/evaluations",
    label: "Evaluations",
    description: "CSV benchmark runs and retrieval quality",
    icon: BarChart3,
  },
  {
    href: "/settings",
    label: "Settings",
    description: "Model routing, embeddings, and crawl rules",
    icon: Settings,
  },
];

const ROUTE_TITLES: Record<string, { title: string; subtitle: string }> = {
  "/": { title: "Dashboard", subtitle: "Workspace overview and AI provider status" },
  "/knowledge": { title: "Knowledge Brain", subtitle: "Source-grounded Q&A with document inspection" },
  "/emails": { title: "Email Assistant", subtitle: "Groq triage and consultant-approved client responses" },
  "/scope": { title: "Meeting & Scope", subtitle: "Discovery synthesis, feasibility, and 3-point estimates" },
  "/evaluations": { title: "Evaluations", subtitle: "Retrieval precision, groundedness, and latency runs" },
  "/settings": { title: "Settings", subtitle: "Provider health, local embeddings, and ingestion rules" },
};

const loginSchema = z.object({
  email: z.string().email("Enter a valid consultant email address"),
  password: z.string().min(4, "Password must be at least 4 characters"),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { toast } = useToast();
  const { user, isAuthenticated, login, devLogin, logout } = useAuth();

  const [sidebarCollapsed, setSidebarCollapsed] = React.useState(false);
  const [searchOpen, setSearchOpen] = React.useState(false);
  const [searchQuery, setSearchQuery] = React.useState("");
  const [authDialogOpen, setAuthDialogOpen] = React.useState(false);
  const [alertsOpen, setAlertsOpen] = React.useState(false);

  const { data: healthResult } = useQuery({
    queryKey: ["health-status"],
    queryFn: () => apiClient.getHealth(),
  });

  const { data: emailsResult } = useQuery({
    queryKey: ["emails-summary"],
    queryFn: () => apiClient.getEmails(),
  });

  const { data: sourcesResult } = useQuery({
    queryKey: ["sources-summary", isAuthenticated],
    queryFn: async () => {
      try {
        return await apiClient.getSources();
      } catch {
        return { data: [], isOffline: false };
      }
    },
  });

  const pendingReviews =
    emailsResult?.data.items.filter((item) => item.draftStatus === "AI-Generated Draft") ?? [];
  const elevatedEmails =
    emailsResult?.data.items.filter((item) => item.risk === "Elevated" || item.urgency === "High") ??
    [];
  const alertCount = pendingReviews.length;

  const providersHealthy =
    healthResult?.data.providers.every((p) => p.configured && p.healthy) ?? true;
  const isBackendLive = healthResult ? !healthResult.isOffline : false;

  const currentMeta = ROUTE_TITLES[pathname] ?? {
    title: "AI Tech Consultant",
    subtitle: "Enterprise advisory workspace",
  };

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: "consultant@aitechconsultant.local",
      password: "demo-password",
    },
  });

  const onLoginSubmit = async (values: LoginFormValues) => {
    try {
      await login(values.email, values.password);
      setAuthDialogOpen(false);
      toast({
        title: "Signed in",
        description: `Authenticated as ${values.email}`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Authentication failed",
        description: err instanceof Error ? err.message : "Invalid credentials",
        variant: "error",
      });
    }
  };

  const handleDevLogin = async () => {
    try {
      await devLogin();
      setAuthDialogOpen(false);
      toast({
        title: "Dev session active",
        description: "Signed in with local consultant JWT token.",
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Dev login failed",
        description: err instanceof Error ? err.message : "Unable to start dev session",
        variant: "error",
      });
    }
  };

  const filteredNav = NAV_ITEMS.filter(
    (item) =>
      item.label.toLowerCase().includes(searchQuery.toLowerCase()) ||
      item.description.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const filteredSources = (sourcesResult?.data ?? []).filter((src) =>
    src.title.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const isKnowledgeRoute = pathname === "/knowledge";

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#F8FAFC] text-[#0F172A]">
      {/* Left Navigation Sidebar */}
      <aside
        className={cn(
          "flex flex-col shrink-0 border-r border-[#E2E8F0] bg-[#FFFFFF] transition-all duration-200",
          sidebarCollapsed ? "w-16" : "w-60"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-[#E2E8F0] px-3">
          {!sidebarCollapsed && (
            <Link href="/" className="flex items-center gap-2.5 min-w-0">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#2563EB] text-white">
                <ShieldCheck className="h-4 w-4" strokeWidth={1.75} />
              </div>
              <div className="min-w-0">
                <p className="truncate text-[13px] font-semibold tracking-tight text-[#0F172A]">
                  AI Tech Consultant
                </p>
                <p className="truncate text-[11px] text-[#64748B]">Enterprise advisory</p>
              </div>
            </Link>
          )}
          {sidebarCollapsed && (
            <Link
              href="/"
              className="mx-auto flex h-7 w-7 items-center justify-center rounded-md bg-[#2563EB] text-white"
              aria-label="AI Tech Consultant"
            >
              <ShieldCheck className="h-4 w-4" strokeWidth={1.75} />
            </Link>
          )}
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-1" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            const linkEl = (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                  active
                    ? "bg-[#EFF6FF] text-[#2563EB]"
                    : "text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]",
                  sidebarCollapsed && "justify-center px-0"
                )}
              >
                <Icon
                  className={cn("h-4 w-4 shrink-0", active ? "text-[#2563EB]" : "text-[#64748B]")}
                  strokeWidth={1.5}
                />
                {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
                {!sidebarCollapsed && item.href === "/emails" && alertCount > 0 && (
                  <span className="ml-auto rounded bg-[#FEF2F2] px-1.5 py-0.5 font-mono text-[11px] text-[#DC2626] tabular-nums">
                    {alertCount}
                  </span>
                )}
              </Link>
            );

            if (sidebarCollapsed) {
              return (
                <Tooltip key={item.href} content={item.label} side="right" className="w-full flex">
                  {linkEl}
                </Tooltip>
              );
            }
            return linkEl;
          })}
        </nav>

        <div className="border-t border-[#E2E8F0] p-2 space-y-1">
          {!sidebarCollapsed && (
            <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-2 text-[11px]">
              <div className="flex items-center justify-between">
                <span className="font-medium text-[#0F172A]">API connection</span>
                <span className="inline-flex items-center gap-1 font-mono text-[10px]">
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      isBackendLive ? "bg-[#16A34A]" : "bg-[#D97706]"
                    )}
                  />
                  {isBackendLive ? "Live" : "Offline Preview"}
                </span>
              </div>
              <p className="mt-0.5 truncate font-mono text-[10px] text-[#64748B]">
                {apiClient.baseUrl}
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={() => setSidebarCollapsed((c) => !c)}
            className="flex w-full items-center justify-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" strokeWidth={1.5} />
            ) : (
              <>
                <PanelLeftClose className="h-4 w-4" strokeWidth={1.5} />
                <span>Collapse sidebar</span>
              </>
            )}
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        {/* Top Header */}
        <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[#E2E8F0] bg-[#FFFFFF] px-5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="truncate text-[15px] font-semibold text-[#0F172A]">
                {currentMeta.title}
              </h1>
              {!isBackendLive && (
                <Badge variant="warning" className="hidden sm:inline-flex">
                  Offline Preview Mode
                </Badge>
              )}
            </div>
            <p className="hidden sm:block truncate text-xs text-[#64748B]">
              {currentMeta.subtitle}
            </p>
          </div>

          <div className="flex items-center gap-2">
            {/* Search Trigger */}
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              className="inline-flex h-8 items-center gap-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 text-xs text-[#64748B] hover:border-[#CBD5E1] hover:text-[#0F172A] cursor-pointer"
            >
              <Search className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span className="hidden md:inline">Search workspace</span>
              <kbd className="hidden md:inline rounded border border-[#E2E8F0] bg-[#FFFFFF] px-1.5 py-0.5 font-mono text-[10px] text-[#64748B]">
                Ctrl K
              </kbd>
            </button>

            {/* Provider Health Indicator */}
            <Link
              href="/settings"
              className="hidden sm:inline-flex h-8 items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
              title="View AI provider health in Settings"
            >
              <Activity className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  providersHealthy ? "bg-[#16A34A]" : "bg-[#D97706]"
                )}
              />
              <span>Gemini / Groq</span>
            </Link>

            {/* Escalation / Notification Badge */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setAlertsOpen((o) => !o)}
                className="relative inline-flex h-8 w-8 items-center justify-center rounded-md border border-[#E2E8F0] bg-[#FFFFFF] text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#0F172A] cursor-pointer"
                aria-label="Open escalations and review queue"
              >
                <Bell className="h-4 w-4" strokeWidth={1.5} />
                {alertCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#DC2626] px-1 font-mono text-[10px] font-medium text-white tabular-nums">
                    {alertCount}
                  </span>
                )}
              </button>

              {alertsOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] shadow-lg z-40">
                  <div className="flex items-center justify-between border-b border-[#E2E8F0] px-3.5 py-2.5">
                    <span className="text-xs font-semibold text-[#0F172A]">
                      Escalations & approvals
                    </span>
                    <Badge variant={elevatedEmails.length > 0 ? "warning" : "neutral"}>
                      {alertCount} pending
                    </Badge>
                  </div>
                  <div className="divide-y divide-[#E2E8F0] max-h-64 overflow-y-auto">
                    {pendingReviews.length === 0 ? (
                      <p className="px-3.5 py-4 text-xs text-[#64748B]">
                        No pending drafts or escalations.
                      </p>
                    ) : (
                      pendingReviews.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => {
                            setAlertsOpen(false);
                            router.push("/emails");
                          }}
                          className="flex w-full items-start justify-between gap-2 px-3.5 py-2.5 text-left hover:bg-[#F8FAFC] cursor-pointer"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-xs font-medium text-[#0F172A]">
                              {item.subject}
                            </p>
                            <p className="text-[11px] text-[#64748B] mt-0.5">
                              {item.senderName} · {item.risk} risk
                            </p>
                          </div>
                          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#64748B] mt-0.5" />
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Auth / JWT Status */}
            {isAuthenticated && user ? (
              <button
                type="button"
                onClick={() => setAuthDialogOpen(true)}
                className="inline-flex h-8 items-center gap-2 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC] cursor-pointer"
              >
                <span className="h-2 w-2 rounded-full bg-[#16A34A]" />
                <span className="hidden md:inline max-w-[130px] truncate">{user.fullName}</span>
                <span className="md:hidden">Auth</span>
              </button>
            ) : (
              <Button variant="outline" size="sm" onClick={() => setAuthDialogOpen(true)}>
                <KeyRound className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Sign in</span>
              </Button>
            )}
          </div>
        </header>

        {/* Page Body */}
        <main
          className={cn(
            "flex-1 min-h-0",
            isKnowledgeRoute ? "overflow-hidden" : "overflow-y-auto p-5"
          )}
        >
          {children}
        </main>
      </div>

      {/* Global Search Modal */}
      <Dialog
        open={searchOpen}
        onOpenChange={setSearchOpen}
        title="Search workspace"
        description="Jump to a module or inspect an indexed Knowledge Brain source."
        maxWidthClass="max-w-lg"
      >
        <div className="space-y-4">
          <Input
            placeholder="Filter routes or knowledge sources..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            autoFocus
          />

          <div className="space-y-1">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
              Modules
            </p>
            {filteredNav.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.href}
                  type="button"
                  onClick={() => {
                    setSearchOpen(false);
                    router.push(item.href);
                  }}
                  className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left hover:bg-[#F1F5F9] cursor-pointer"
                >
                  <div className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 text-[#64748B]" strokeWidth={1.5} />
                    <div>
                      <p className="text-xs font-medium text-[#0F172A]">{item.label}</p>
                      <p className="text-[11px] text-[#64748B]">{item.description}</p>
                    </div>
                  </div>
                  <ChevronRight className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
                </button>
              );
            })}
          </div>

          {filteredSources.length > 0 && (
            <div className="space-y-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                Knowledge sources
              </p>
              {filteredSources.slice(0, 4).map((src) => (
                <button
                  key={src.id}
                  type="button"
                  onClick={() => {
                    setSearchOpen(false);
                    router.push(`/knowledge?source=${encodeURIComponent(src.id)}`);
                  }}
                  className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left hover:bg-[#F1F5F9] cursor-pointer"
                >
                  <span className="truncate text-xs font-medium text-[#0F172A]">{src.title}</span>
                  <Badge variant="neutral" className="font-mono text-[10px]">
                    {src.pagesCount}p
                  </Badge>
                </button>
              ))}
            </div>
          )}
        </div>
      </Dialog>

      {/* Dev / JWT Auth Dialog */}
      <Dialog
        open={authDialogOpen}
        onOpenChange={setAuthDialogOpen}
        title="Consultant authentication"
        description="Sign in with JWT credentials or activate a local development session."
        maxWidthClass="max-w-md"
      >
        {isAuthenticated && user ? (
          <div className="space-y-4">
            <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 space-y-1.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[#64748B]">Signed in as</span>
                <Badge variant="success">{user.role}</Badge>
              </div>
              <p className="font-medium text-[#0F172A]">{user.fullName}</p>
              <p className="font-mono text-[11px] text-[#64748B]">{user.email}</p>
            </div>
            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  logout();
                  setAuthDialogOpen(false);
                  toast({ title: "Signed out", variant: "info" });
                }}
              >
                <LogOut className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Sign out</span>
              </Button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit(onLoginSubmit)} className="space-y-4">
            <Input
              label="Consultant email"
              type="email"
              error={errors.email?.message}
              {...register("email")}
            />
            <Input
              label="Password"
              type="password"
              error={errors.password?.message}
              {...register("password")}
            />
            <div className="flex items-center justify-between pt-2 border-t border-[#E2E8F0]">
              <Button type="button" variant="secondary" size="sm" onClick={() => void handleDevLogin()}>
                Use dev login
              </Button>
              <Button type="submit" variant="primary" size="sm" loading={isSubmitting}>
                Sign in with JWT
              </Button>
            </div>
          </form>
        )}
      </Dialog>
    </div>
  );
}
