import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "./globals.css";

const siteUrl = new URL("https://olgabelkova.ru");

export const metadata: Metadata = {
  metadataBase: siteUrl,
  title: "Ольга Белкова — директор по развитию и руководитель стратегических проектов",
  description:
    "Ольга Белкова — руководитель стратегических проектов с опытом более 20 лет. ESG, развитие человеческого капитала, образовательные, культурные и социально значимые инициативы.",
  icons: {
    icon: "/favicon.png",
  },
  openGraph: {
    url: siteUrl,
    title: "Ольга Белкова — стратегические проекты и развитие",
    description:
      "Стратегия, ESG, человеческий капитал, молодёжная политика и общественно значимые проекты.",
    type: "website",
    locale: "ru_RU",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#050505",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ru">
      <body>{children}</body>
    </html>
  );
}
