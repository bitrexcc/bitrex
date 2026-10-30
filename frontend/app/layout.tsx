import type { Metadata, Viewport } from "next";

import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: {
    default: "Bitrex — crypto futures paper trading",
    template: "%s · Bitrex",
  },
  description:
    "Bitrex is a cryptocurrency perpetual futures paper-trading simulator. Virtual balances only: no real money, no real orders, no exchange connectivity.",
  applicationName: "Bitrex",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#06070a",
  colorScheme: "dark",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-dvh bg-canvas text-foreground antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
