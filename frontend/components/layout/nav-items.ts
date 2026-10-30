import {
  ArrowLeftRight,
  BarChart3,
  CreditCard,
  Gauge,
  History,
  LayoutDashboard,
  Layers,
  ListOrdered,
  ScrollText,
  Server,
  Settings,
  ShieldCheck,
  User,
  Users,
  Flag,
  Wallet,
} from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: typeof Gauge;
  description?: string;
}

export const TRADING_NAV: NavItem[] = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/markets", label: "Markets", icon: BarChart3 },
  { href: "/trade/BTCUSDT", label: "Trade", icon: ArrowLeftRight },
  { href: "/positions", label: "Positions", icon: Layers },
  { href: "/orders", label: "Orders", icon: ListOrdered },
  { href: "/trade-history", label: "History", icon: History },
  { href: "/assets", label: "Assets", icon: Wallet },
  { href: "/subscription", label: "Plan", icon: CreditCard },
];

export const SECONDARY_NAV: NavItem[] = [
  { href: "/profile", label: "Profile", icon: User },
  { href: "/settings", label: "Settings", icon: Settings },
];

export const ADMIN_NAV: NavItem[] = [
  { href: "/admin", label: "Overview", icon: Gauge },
  { href: "/admin/users", label: "Users", icon: Users },
  { href: "/admin/events", label: "Events", icon: ScrollText },
  { href: "/admin/orders", label: "Orders", icon: ListOrdered },
  { href: "/admin/positions", label: "Positions", icon: Layers },
  { href: "/admin/trades", label: "Trades", icon: BarChart3 },
  { href: "/admin/system", label: "System", icon: Server },
  { href: "/admin/feature-flags", label: "Flags", icon: Flag },
  { href: "/admin/audit", label: "Audit", icon: ShieldCheck },
];
