import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Menu,
  X,
  Radar,
  Video,
  Brain,
  Bell,
  Layers,
  ShieldCheck,
  CheckCircle2,
} from "lucide-react";
import { BrandName, Logo } from "../layouts/AppHeader";

const NAV = [
  { label: "Overview", href: "#overview" },
  { label: "Capabilities", href: "#capabilities" },
  { label: "How it works", href: "#how-it-works" },
  { label: "About", href: "#about" },
];

const CAPABILITIES = [
  {
    icon: Video,
    title: "AI Video Analysis",
    description:
      "Every sampled frame is described, objects are extracted with attributes, and observations are stored with full context.",
  },
  {
    icon: Layers,
    title: "Frame-by-Frame Indexing",
    description:
      "Frames are persisted with captions, objects, telemetry and event links, searchable through full-text indexing.",
  },
  {
    icon: Bell,
    title: "Contextual Alerts",
    description:
      "Rules correlate observations across time - loitering, repeated entries, restricted zones and drone safety.",
  },
  {
    icon: Brain,
    title: "AI Security Analyst",
    description:
      "Ask questions about the property and get evidence-backed answers grounded in stored records and frame IDs.",
  },
];

const HOW_IT_WORKS = [
  { n: "01", title: "Drone captures video & telemetry", description: "A docked drone streams video and flight telemetry to the platform." },
  { n: "02", title: "AI analyzes visual observations", description: "Sampled frames are described and objects are detected with attributes." },
  { n: "03", title: "Activities are correlated across time", description: "Observations are grouped into events instead of isolated incidents." },
  { n: "04", title: "Security rules generate alerts", description: "Configurable rules flag loitering, entries, zones and drone safety." },
  { n: "05", title: "The analyst retrieves history", description: "The AI analyst answers questions using indexed evidence." },
];

const TRUST_POINTS = [
  "Real OpenCV frame extraction & indexing",
  "Evidence-backed AI analyst, never guesswork",
  "Rule-based alerts from actual event processing",
  "Simulated telemetry, clearly labelled",
  "Heuristic vision analysis by default - no cloud model required",
];

export default function LandingPage() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  return (
    <div className="min-h-screen bg-white">
      {/* Navigation */}
      <header className="sticky top-0 z-40 border-b border-line/70 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 w-full max-w-page flex-wrap items-center justify-between gap-2 px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <Logo />
            <BrandName />
          </Link>
          <nav className="hidden items-center gap-8 md:flex">
            {NAV.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="text-sm font-medium text-ink-500 transition-colors hover:text-ink-900"
              >
                {item.label}
              </a>
            ))}
          </nav>
          {/* UX-05 fix: mobile section menu with keyboard-accessible toggle */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileNavOpen((v) => !v)}
              className="btn-ghost md:hidden"
              aria-expanded={mobileNavOpen}
              aria-controls="mobile-nav"
              aria-label="Toggle navigation menu"
            >
              {mobileNavOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div className="flex flex-wrap items-center gap-2">
              <Link to="/signin" className="btn-ghost">
                Sign in
              </Link>
              <Link to="/signin" className="btn-primary">
                Get started
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
          {mobileNavOpen && (
            <nav
              id="mobile-nav"
              className="absolute left-0 right-0 top-full z-50 border-b border-line bg-white px-4 py-3 md:hidden"
            >
              {NAV.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileNavOpen(false)}
                  className="block py-2 text-sm font-medium text-ink-600 hover:text-brand-700"
                >
                  {item.label}
                </a>
              ))}
            </nav>
          )}
        </div>
      </header>

      {/* Hero — hero image integrated seamlessly into the background */}
      <section className="relative overflow-hidden bg-navy-950 text-white">
        {/* Full-bleed background image with a navy gradient overlay for readability */}
        <div className="absolute inset-0">
          <img
            src="/hero.jpg"
            alt=""
            aria-hidden="true"
            className="h-full w-full object-cover"
          />
        </div>
        <div className="absolute inset-0 bg-gradient-to-r from-navy-950 via-navy-950/85 to-navy-950/40" />
        <div className="absolute inset-0 bg-gradient-to-t from-navy-950/80 via-transparent to-navy-950/30" />

        <div className="relative mx-auto max-w-page px-4 py-28 sm:px-6 lg:py-36 lg:px-8">
          <div className="max-w-2xl">
            <span className="badge border border-white/20 bg-white/10 text-brand-200">
              <Radar className="h-3.5 w-3.5" />
              AI-powered drone security intelligence
            </span>
            <h1 className="mt-6 font-display text-4xl font-semibold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl">
              Intelligent Security.
              <br />
              <span className="text-brand-400">Continuous Awareness.</span>
            </h1>
            <p className="mt-6 max-w-xl text-base leading-relaxed text-white/80 sm:text-lg">
              Transform drone surveillance into actionable intelligence with AI-powered video
              analysis, contextual event detection, and real-time security monitoring.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link to="/signin" className="btn-primary px-7 py-3.5 text-base">
                Get Started
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#capabilities" className="btn-outline-light px-6 py-3.5 text-base">
                Explore Features
              </a>
            </div>
            <p className="mt-5 text-xs text-white/50">
              Local demonstration build · simulated drone telemetry · real video &amp; image processing
            </p>
          </div>
        </div>
      </section>

      {/* Overview strip */}
      <section id="overview" className="mx-auto max-w-page px-4 py-20 sm:px-6 lg:px-8">
        <div className="grid gap-5 sm:grid-cols-3">
          {[
            { stat: "Frame-level", label: "Full indexing of every processed frame with searchable descriptions" },
            { stat: "Contextual", label: "Events correlated across time with persistent evidence" },
            { stat: "Evidence-backed", label: "An AI analyst that answers from stored records, never from guesswork" },
          ].map((item) => (
            <div key={item.stat} className="card p-7">
              <p className="font-display text-2xl font-semibold text-brand-700">{item.stat}</p>
              <p className="mt-2 text-sm leading-relaxed text-ink-500">{item.label}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Capabilities */}
      <section id="capabilities" className="mx-auto max-w-page px-4 py-20 sm:px-6 lg:px-8">
        <SectionHeading
          eyebrow="Capabilities"
          title="One platform for monitoring, investigation and response"
          subtitle="From raw drone video to indexed observations, correlated events and actionable alerts."
        />
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {CAPABILITIES.map((cap) => (
            <div key={cap.title} className="card group p-7 transition-colors hover:border-brand-200">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 transition-colors group-hover:bg-brand-600 group-hover:text-white">
                <cap.icon className="h-6 w-6" />
              </span>
              <h3 className="mt-5 font-display text-base font-semibold text-ink-900">{cap.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-500">{cap.description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works — Jocata numbered process */}
      <section id="how-it-works" className="bg-canvas py-20">
        <div className="mx-auto max-w-page px-4 sm:px-6 lg:px-8">
          <SectionHeading
            eyebrow="How it works"
            title="From drone feed to security decision"
            subtitle="A clear pipeline: capture, analyze, correlate, alert and investigate."
          />
          <div className="mt-12 grid gap-5 md:grid-cols-5">
            {HOW_IT_WORKS.map((step) => (
              <div key={step.n} className="card p-6">
                <span className="font-display text-3xl font-bold text-brand-200">{step.n}</span>
                <h3 className="mt-4 text-sm font-semibold leading-snug text-ink-900">{step.title}</h3>
                <p className="mt-2 text-xs leading-relaxed text-ink-500">{step.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Trust */}
      <section id="trust" className="mx-auto max-w-page px-4 py-20 sm:px-6 lg:px-8">
        <SectionHeading
          eyebrow="Trust"
          title="Built on a verified, evidence-first pipeline"
          subtitle="Every capability is real or explicitly labelled as simulated - nothing is fabricated."
        />
        <div className="mt-10 grid gap-4 sm:grid-cols-2">
          {TRUST_POINTS.map((p) => (
            <div key={p} className="card flex items-start gap-4 p-6">
              <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-green-50 text-success">
                <CheckCircle2 className="h-4 w-4" />
              </span>
              <p className="text-sm font-medium text-ink-800">{p}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Final CTA */}
      <section className="mx-auto max-w-page px-4 pb-20 sm:px-6 lg:px-8">
        <div className="rounded-3xl bg-navy-900 px-8 py-16 text-center text-white shadow-hero sm:px-16">
          <h2 className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">
            Enter the operations console
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-white/70">
            Sign in to AeroSentinel and explore monitoring, indexing, alerts and the AI analyst
            with your own local account.
          </p>
          <div className="mt-9 flex flex-wrap justify-center gap-3">
            <Link to="/signin" className="btn-primary px-7 py-3.5 text-base">
              Get Started
              <ArrowRight className="h-4 w-4" />
            </Link>
            <a href="#capabilities" className="btn-outline-light px-6 py-3.5 text-base">
              Explore Features
            </a>
          </div>
        </div>
      </section>

      {/* About the prototype */}
      <section id="about" className="mx-auto max-w-page px-4 pb-24 sm:px-6 lg:px-8">
        <div className="card flex flex-col items-center gap-6 p-10 text-center sm:p-12">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-navy-900 text-brand-300">
            <ShieldCheck className="h-7 w-7" />
          </span>
          <div>
            <p className="label-eyebrow">About this prototype</p>
            <h2 className="mt-2 font-display text-3xl font-semibold tracking-tight text-ink-900">
              Local, evidence-focused review
            </h2>
          </div>
          <p className="max-w-md text-sm leading-relaxed text-ink-500">
            AeroSentinel demonstrates a locally-run workflow for simulated telemetry, prerecorded
            video, indexed observations, rule-based alerts and human review. It is not connected to
            a physical drone or live camera.
          </p>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-line bg-canvas">
        <div className="mx-auto grid max-w-page gap-10 px-4 py-14 sm:px-6 md:grid-cols-3 lg:px-8">
          <div>
            <div className="flex items-center gap-2.5">
              <Logo />
              <BrandName />
            </div>
            <p className="mt-3 max-w-xs text-sm leading-relaxed text-ink-500">
              A locally-run prototype for evidence review with clearly labelled simulated data.
            </p>
          </div>
          <FooterCol
            title="Product"
            links={[
              { label: "Overview", href: "#overview" },
              { label: "Capabilities", href: "#capabilities" },
              { label: "How it works", href: "#how-it-works" },
              { label: "About", href: "#about" },
              { label: "Get Started", href: "/signin" },
            ]}
          />
          <div>
            <p className="text-sm font-semibold text-ink-900">Local demonstration</p>
            <ul className="mt-3 space-y-2 text-sm text-ink-500">
              <li className="flex items-start gap-2">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-ink-400" />
                <span>No physical drone or live camera is connected.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ink-400" />
                <span>Telemetry and scenarios are simulated.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ink-400" />
                <span>Default vision analysis uses local heuristics.</span>
              </li>
            </ul>
          </div>
        </div>
        <div className="border-t border-line">
          <div className="mx-auto max-w-page px-4 py-6 text-center sm:px-6 lg:px-8">
            <p className="text-xs text-ink-400">
              © 2026 AeroSentinel — Drone Security Analyst. Built as a local demonstration.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}

function SectionHeading({
  eyebrow,
  title,
  subtitle,
}: {
  eyebrow: string;
  title: string;
  subtitle: string;
}) {
  return (
    <div className="max-w-2xl">
      <p className="label-eyebrow">{eyebrow}</p>
      <h2 className="mt-2 font-display text-3xl font-semibold tracking-tight text-ink-900 sm:text-4xl">
        {title}
      </h2>
      <p className="mt-3 text-base leading-relaxed text-ink-500">{subtitle}</p>
    </div>
  );
}

function FooterCol({ title, links }: { title: string; links: { label: string; href: string }[] }) {
  return (
    <div>
      <p className="text-sm font-semibold text-ink-900">{title}</p>
      <ul className="mt-3 space-y-2.5 text-sm">
        {links.map((l) => (
          <li key={l.label}>
            <a href={l.href} className="text-ink-500 transition-colors hover:text-brand-700">
              {l.label}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
