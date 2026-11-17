import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "./globals.css";

const siteUrl = new URL("https://olgabelkova.ru");

export const metadata: Metadata = {
  metadataBase: siteUrl,
  title: "Ольга Белкова — директор по развитию и руководитель стратегических проектов",
  description:
    "Ольга Белкова — руководитель стратегических проектов с опытом более 20 лет. ESG, развитие человеческого капитала, образовательные, культурные и социально значимые инициативы.",
  alternates: {
    canonical: "/",
  },
  icons: {
    icon: "/favicon.png",
  },
  openGraph: {
    url: siteUrl,
    title: "Ольга Белкова — стратегические проекты и развитие",
    description:
      "Стратегия, ESG, человеческий капитал, молодёжная политика и общественно значимые проекты.",
    siteName: "Ольга Белкова",
    locale: "ru_RU",
    type: "website",
    images: [
      {
        url: "/images/Profile.webp",
        width: 3000,
        height: 4000,
        alt: "Ольга Белкова",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "Ольга Белкова — стратегические проекты и развитие",
    description:
      "Стратегия, ESG, человеческий капитал, молодёжная политика и общественно значимые проекты.",
    images: ["/images/Profile.webp"],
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
      <body>
        {children}
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              "@context": "https://schema.org",
              "@type": "Person",
              name: "Ольга Белкова",
              url: siteUrl.toString(),
              image: new URL("/images/Profile.webp", siteUrl).toString(),
              jobTitle: "Директор по развитию",
              worksFor: { "@type": "Organization", name: "Executive brand" },
            }),
          }}
        />
      </body>
    </html>
  );
}
