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
  Bell,
  ShieldCheck,
  LogOut,
  KeyRound,
  ChevronRight,
  MoreVertical,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { apiClient } from "@/lib/api";
import { useAuth } from "@/components/providers/AppProviders";
import { Badge, Button, Dialog, Input, useToast } from "@/components/ui";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/knowledge", label: "Knowledge Brain", icon: BookOpen },
  { href: "/emails", label: "Email Assistant", icon: Mail },
  { href: "/scope", label: "Meeting & Scope", icon: FileText },
];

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

  const [authDialogOpen, setAuthDialogOpen] = React.useState(false);
  const [alertsOpen, setAlertsOpen] = React.useState(false);
  const [moreMenuOpen, setMoreMenuOpen] = React.useState(false);

  const moreMenuRef = React.useRef<HTMLDivElement | null>(null);
  const alertsRef = React.useRef<HTMLDivElement | null>(null);

  const { data: emailsResult } = useQuery({
    queryKey: ["emails-summary"],
    queryFn: () => apiClient.getEmails(),
  });

  const pendingReviews =
    emailsResult?.data.items.filter((item) => item.draftStatus === "AI-Generated Draft") ?? [];
  const elevatedEmails =
    emailsResult?.data.items.filter((item) => item.risk === "Elevated" || item.urgency === "High") ??
    [];
  const alertCount = pendingReviews.length;

  React.useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (moreMenuRef.current && !moreMenuRef.current.contains(target)) {
        setMoreMenuOpen(false);
      }
      if (alertsRef.current && !alertsRef.current.contains(target)) {
        setAlertsOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMoreMenuOpen(false);
        setAlertsOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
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
        title: "Session active",
        description: "Signed in with consultant session.",
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Sign in failed",
        description: err instanceof Error ? err.message : "Unable to start session",
        variant: "error",
      });
    }
  };

  const isKnowledgeRoute = pathname === "/knowledge";

  return (
    <div className="flex h-screen w-full flex-col overflow-hidden bg-[#FAF9F6] text-[#141413]">
      {/* Top Navigation Bar (No Sidebar) */}
      <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[#E5E4DF] bg-[#FFFFFF] px-4 sm:px-6">
        {/* Left: Brand Identity */}
        <Link href="/" className="flex items-center gap-2.5 min-w-0 group shrink-0">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#141413] text-white transition-editorial group-hover:bg-[#2563EB]">
            <ShieldCheck className="h-4 w-4" strokeWidth={1.6} />
          </div>
          <div className="min-w-0">
            <p className="truncate text-[16px] font-medium text-[#141413]">
              AI Tech Consultant
            </p>
          </div>
        </Link>

        {/* Center: Clean Top Pill Navigation */}
        <nav
          className="hidden md:flex items-center gap-1 rounded-full border border-[#E5E4DF] bg-[#FAF9F6] p-1"
          aria-label="Primary navigation"
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-editorial",
                  active
                    ? "bg-[#2563EB] text-white shadow-[0_1px_4px_rgba(37,99,235,0.25)]"
                    : "text-[#5C5B57] hover:bg-[#FFFFFF] hover:text-[#141413]"
                )}
              >
                <Icon
                  className={cn("h-3.5 w-3.5 shrink-0", active ? "text-white" : "text-[#5C5B57]")}
                  strokeWidth={1.6}
                />
                <span>{item.label}</span>
                {item.href === "/emails" && alertCount > 0 && (
                  <span
                    className={cn(
                      "ml-0.5 rounded-full px-1.5 py-0.2 font-mono text-[10px] tabular-nums",
                      active ? "bg-white/20 text-white" : "bg-[#FEF2F2] text-[#DC2626]"
                    )}
                  >
                    {alertCount}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        {/* Right Corner: Alerts, Auth, Three-Dots (Evaluations & Settings) */}
        <div className="flex items-center gap-2 shrink-0">
          {/* Escalation / Notification Badge */}
          <div className="relative" ref={alertsRef}>
            <button
              type="button"
              onClick={() => {
                setAlertsOpen((o) => !o);
                setMoreMenuOpen(false);
              }}
              className="relative inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#E5E4DF] bg-[#FFFFFF] text-[#5C5B57] transition-editorial hover:bg-[#F3F2EE] hover:text-[#141413] cursor-pointer"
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
              <div className="animate-editorial-in absolute right-0 mt-2 w-80 rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] shadow-lg z-40">
                <div className="flex items-center justify-between border-b border-[#E5E4DF] px-3.5 py-2.5">
                  <span className="text-xs font-semibold text-[#141413]">
                    Escalations &amp; approvals
                  </span>
                  <Badge variant={elevatedEmails.length > 0 ? "warning" : "neutral"}>
                    {alertCount} pending
                  </Badge>
                </div>
                <div className="divide-y divide-[#E5E4DF] max-h-64 overflow-y-auto">
                  {pendingReviews.length === 0 ? (
                    <p className="px-3.5 py-4 text-xs text-[#5C5B57]">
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
                        className="flex w-full items-start justify-between gap-2 px-3.5 py-2.5 text-left transition-editorial hover:bg-[#FAF9F6] cursor-pointer"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-xs font-medium text-[#141413]">
                            {item.subject}
                          </p>
                          <p className="text-[11px] text-[#5C5B57] mt-0.5">
                            {item.senderName} · {item.risk} risk
                          </p>
                        </div>
                        <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#5C5B57] mt-0.5" />
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Auth / Session Status */}
          {isAuthenticated && user ? (
            <button
              type="button"
              onClick={() => setAuthDialogOpen(true)}
              className="inline-flex h-8 items-center gap-2 rounded-lg border border-[#E5E4DF] bg-[#FFFFFF] px-2.5 text-xs font-medium text-[#141413] transition-editorial hover:bg-[#F3F2EE] cursor-pointer"
            >
              <span className="h-2 w-2 rounded-full bg-[#16A34A]" />
              <span className="hidden sm:inline max-w-[140px] truncate">{user.fullName}</span>
              <span className="sm:hidden">Account</span>
            </button>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setAuthDialogOpen(true)}>
              <KeyRound className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Sign in</span>
            </Button>
          )}

          {/* Right Corner Three-Dots Menu (Settings & Evaluations) */}
          <div className="relative" ref={moreMenuRef}>
            <button
              type="button"
              onClick={() => {
                setMoreMenuOpen((o) => !o);
                setAlertsOpen(false);
              }}
              className={cn(
                "inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#E5E4DF] bg-[#FFFFFF] text-[#5C5B57] transition-editorial hover:bg-[#F3F2EE] hover:text-[#141413] cursor-pointer",
                (moreMenuOpen || pathname === "/settings" || pathname === "/evaluations") &&
                  "border-[#CBD5E1] bg-[#F3F2EE] text-[#141413]"
              )}
              aria-label="Workspace options: Evaluations and Settings"
              aria-expanded={moreMenuOpen}
            >
              <MoreVertical className="h-4 w-4" strokeWidth={1.5} />
            </button>

            {moreMenuOpen && (
              <div className="animate-editorial-in absolute right-0 mt-2 w-52 rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-1.5 shadow-lg z-40">
                <Link
                  href="/evaluations"
                  onClick={() => setMoreMenuOpen(false)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-editorial",
                    pathname === "/evaluations"
                      ? "bg-[#EFF6FF] text-[#2563EB]"
                      : "text-[#141413] hover:bg-[#F3F2EE]"
                  )}
                >
                  <BarChart3 className="h-4 w-4 text-[#5C5B57]" strokeWidth={1.5} />
                  <span>Evaluations</span>
                </Link>
                <Link
                  href="/settings"
                  onClick={() => setMoreMenuOpen(false)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-editorial",
                    pathname === "/settings"
                      ? "bg-[#EFF6FF] text-[#2563EB]"
                      : "text-[#141413] hover:bg-[#F3F2EE]"
                  )}
                >
                  <Settings className="h-4 w-4 text-[#5C5B57]" strokeWidth={1.5} />
                  <span>Settings</span>
                </Link>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Mobile Nav Strip (< md) */}
      <nav
        className="flex md:hidden items-center gap-1 overflow-x-auto border-b border-[#E5E4DF] bg-[#FFFFFF] px-4 py-2"
        aria-label="Mobile navigation"
      >
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-editorial",
                active ? "bg-[#2563EB] text-white" : "text-[#5C5B57] hover:bg-[#F3F2EE]"
              )}
            >
              <Icon className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Full-Width Page Body */}
      <main
        className={cn(
          "flex-1 min-h-0",
          isKnowledgeRoute ? "overflow-hidden" : "overflow-y-auto p-6"
        )}
      >
        <div key={pathname} className={cn("h-full", !isKnowledgeRoute && "animate-editorial-in")}>
          {children}
        </div>
      </main>

      {/* Dev / Session Auth Dialog */}
      <Dialog
        open={authDialogOpen}
        onOpenChange={setAuthDialogOpen}
        title="Consultant authentication"
        description="Sign in with your consultant credentials or activate a local workspace session."
        maxWidthClass="max-w-md"
      >
        {isAuthenticated && user ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-[#E5E4DF] bg-[#FAF9F6] p-3.5 space-y-1.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[#5C5B57]">Signed in as</span>
                <Badge variant="success">{user.role}</Badge>
              </div>
              <p className="font-medium text-[#141413]">{user.fullName}</p>
              <p className="font-mono text-[11px] text-[#5C5B57]">{user.email}</p>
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
            <div className="flex items-center justify-between pt-2 border-t border-[#E5E4DF]">
              <Button type="button" variant="secondary" size="sm" onClick={() => void handleDevLogin()}>
                Use dev login
              </Button>
              <Button type="submit" variant="primary" size="sm" loading={isSubmitting}>
                Sign in
              </Button>
            </div>
          </form>
        )}
      </Dialog>
    </div>
  );
}
