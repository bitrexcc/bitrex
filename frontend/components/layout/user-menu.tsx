"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronDown, LogOut, Settings, ShieldCheck, User } from "lucide-react";
import { toast } from "sonner";

import { useAuth } from "@/lib/auth/auth-context";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export function UserMenu() {
  const { user, isAdmin, logout } = useAuth();
  const router = useRouter();

  if (!user) return null;

  async function handleLogout() {
    try {
      await logout();
      router.replace("/login");
    } catch {
      toast.error("Signed out locally, but the server could not revoke the session.");
      router.replace("/login");
    }
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className="flex items-center gap-2 rounded-md border border-line bg-raised px-2 py-1.5 text-xs text-muted transition-colors hover:text-foreground"
        >
          <span className="grid h-5 w-5 place-items-center rounded-full bg-brand/15 text-[0.625rem] font-semibold text-brand">
            {user.displayName.slice(0, 2).toUpperCase()}
          </span>
          <span className="hidden max-w-[7rem] truncate sm:block">{user.displayName}</span>
          <ChevronDown className="h-3 w-3 text-faint" aria-hidden />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuLabel>
          {user.email}
          <span className="mt-1 block normal-case tracking-normal text-faint">
            {user.roles.join(" · ")}
          </span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link href="/profile">
            <User className="h-3.5 w-3.5" aria-hidden /> Profile
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link href="/settings">
            <Settings className="h-3.5 w-3.5" aria-hidden /> Settings
          </Link>
        </DropdownMenuItem>
        {isAdmin ? (
          <DropdownMenuItem asChild>
            <Link href="/admin">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden /> Admin console
            </Link>
          </DropdownMenuItem>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void handleLogout()} className="text-negative">
          <LogOut className="h-3.5 w-3.5" aria-hidden /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
