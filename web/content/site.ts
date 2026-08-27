/**
 * Every word and number on the site, in one file.
 *
 * Components are layout; this is content. Figures live beside the method that
 * produced them so nobody quotes one without the other.
 */

export const company = {
  name: "OnPrem AI",
  what: "Private AI assistants that run inside your business.",
  email: "hello@onprem.ai",
  repo: "https://github.com/SMalshe/Final-Agent-8B",
};

export const nav = [
  { label: "Product", href: "/product" },
  { label: "Solutions", href: "/solutions" },
  { label: "Security", href: "/security" },
  { label: "Company", href: "/company" },
];

/* ------------------------------------------------------------------ home -- */

export const home = {
  eyebrow: "Private AI for real work",
  headline: "AI that works your email, calendar and documents — without sending them anywhere.",
  sub: "OnPrem AI builds assistants that run on hardware you already own. Your files stay on your machines. There is no per-message bill.",
  primary: { label: "Request a demo", href: "/contact" },
  secondary: { label: "See how it works", href: "/product" },

  pillars: [
    {
      title: "Runs on your hardware",
      body: "The model runs on a laptop or a server in your office. Nothing is sent to an outside AI service.",
    },
    {
      title: "No usage bills",
      body: "You are not charged per message or per document. Once it is installed, running it costs electricity.",
    },
    {
      title: "Built around your work",
      body: "We start from the jobs your team actually repeats, and build the assistant to do those.",
    },
  ],

  proof: {
    eyebrow: "Independently scored",
    heading: "Small models are unreliable on their own. Ours finish the job.",
    body: "The hard part of a private assistant is that a model small enough to run in your office makes more mistakes. We built a control layer that catches them. In a blind test of 240 runs, the same model went from finishing 43% of tasks to finishing 67%.",
    bars: [
      { name: "With our control layer", detail: "80 of 120 tasks", value: 66.7, emphasis: true },
      { name: "Model on its own", detail: "52 of 120 tasks", value: 43.3, emphasis: false },
    ],
    method:
      "120 paired scenarios, 240 runs, order-balanced, graded blind. A task counted only if the finished state was correct. Same model and tools on both sides.",
  },

  steps: [
    {
      title: "We learn the work",
      body: "A short session on the tasks your team repeats — the reports, the scheduling, the follow-ups.",
    },
    {
      title: "We build the assistant",
      body: "We connect it to the tools you already use and teach it your formats, names and rules.",
    },
    {
      title: "We install and stay on",
      body: "It runs on your hardware. We keep improving it as your work changes.",
    },
  ],

  closing: {
    heading: "See it run on your own work.",
    body: "Send us two or three tasks your team repeats. We will show you the assistant doing them.",
    cta: { label: "Request a demo", href: "/contact" },
  },
};

/* --------------------------------------------------------------- product -- */

export const product = {
  hero: {
    eyebrow: "The product",
    headline: "An assistant that does the work, not just the talking.",
    sub: "It reads your mail, checks your calendar, writes the file and tells you what it did. You watch each step and approve anything that leaves the building.",
  },

  does: [
    {
      title: "Email",
      body: "Reads and searches your inbox, drafts replies, and writes the follow-up you keep forgetting. Drafts wait for you to send them.",
    },
    {
      title: "Calendar",
      body: "Finds free time, books meetings and moves them. It can read several calendars at once and answer as if they were one.",
    },
    {
      title: "Documents",
      body: "Builds real PowerPoint and Excel files you can open and edit. Not a description of a deck — the deck.",
    },
    {
      title: "Your files",
      body: "Point it at a folder and it can read, sort and write inside it. It cannot touch anything outside the folders you choose.",
    },
  ],

  reliability: {
    eyebrow: "Why it finishes",
    heading: "A control layer between the model and your tools.",
    body: "A small model usually understands the request and gets the details wrong — a mistyped field, a date in the wrong format. Left alone it wastes its attempts on those mistakes. Our layer fixes them in ordinary code, for free, and saves the model for real decisions.",
    points: [
      {
        title: "It corrects the small mistakes itself",
        body: "Wrong field names, bad dates, malformed output. Fixed before the model ever sees an error.",
      },
      {
        title: "It asks instead of guessing",
        body: "If an action looks wrong — a date the request never mentioned — it checks with itself once rather than charging ahead.",
      },
      {
        title: "It checks its own work",
        body: "Before it says it is done, it re-reads the request against what actually happened.",
      },
      {
        title: "It gets better with use",
        body: "It reviews its own history and adjusts its settings, keeping a change only when the next runs go better.",
      },
    ],
  },

  app: {
    eyebrow: "The app",
    heading: "You can see everything it does.",
    body: "It is a desktop app, not a black box. Each step appears as a line of plain English while it happens, anything that sends or deletes asks first, and every run is logged.",
    facts: [
      "Runs as a normal desktop application on Mac and Windows",
      "Each step shown in plain language as it happens",
      "Approval required before anything is sent or deleted",
      "Full log of every run kept on your machine",
    ],
  },

  specs: [
    ["Runs on", "A recent laptop or a small office server"],
    ["Needs", "About 6 GB of disk for the model"],
    ["Speed", "Seconds per step — a short task takes a minute or two"],
    ["Connects to", "Gmail, Outlook, Google Calendar, Microsoft 365, local folders"],
    ["Data leaves", "Only to the services you connect, never to an AI provider"],
  ],
};

/* ------------------------------------------------------------- solutions -- */

export const solutions = {
  hero: {
    eyebrow: "Solutions",
    headline: "Built for the work your team repeats.",
    sub: "We do not sell a generic chatbot. We look at what your people do every week, and build an assistant that does those jobs the way you already do them.",
  },

  industries: [
    {
      title: "Professional services",
      body: "Client updates, meeting notes into follow-ups, recurring reports. The kind of work that is quick to do and easy to forget.",
      examples: ["Turn a meeting into a summary and a follow-up email", "Assemble the monthly client report", "Chase the outstanding items"],
    },
    {
      title: "Property and workspace",
      body: "Bookings, tenant questions, schedules and the paperwork attached to them.",
      examples: ["Answer availability questions from the calendar", "Prepare the weekly occupancy sheet", "Draft renewal reminders"],
    },
    {
      title: "Clinics and practices",
      body: "Work where the files are confidential and sending them to an outside AI service is not an option.",
      examples: ["Sort and file incoming documents", "Draft routine correspondence", "Prepare schedules for the week"],
    },
    {
      title: "Finance and back office",
      body: "Numbers that live in spreadsheets and have to end up in a document someone reads.",
      examples: ["Pull figures into the standard deck", "Reconcile a sheet against emailed statements", "Produce the recurring summary"],
    },
  ],

  custom: {
    eyebrow: "Built to fit",
    heading: "If it has a way in, we can connect it.",
    body: "Most of what we build is the part between the assistant and your systems. Off-the-shelf connections for mail and calendars, and custom ones for the software your industry runs on.",
    points: [
      "Your formats, names and house style, not generic output",
      "Rules about what it may do on its own and what needs a person",
      "Custom connections to the systems you already run",
      "Changes as your process changes, not a fixed product",
    ],
  },
};

/* -------------------------------------------------------------- security -- */

export const security = {
  hero: {
    eyebrow: "Security",
    headline: "Your data never reaches an AI provider.",
    sub: "That is not a policy we promise to keep. It is how the system is built: the model runs on your hardware, so there is nowhere else for your files to go.",
  },

  points: [
    {
      title: "The model runs locally",
      body: "Every word the assistant produces is generated on your own machine. It does not call OpenAI, Anthropic, Google or anyone else.",
    },
    {
      title: "Nothing is used for training",
      body: "There is no outside provider receiving your documents, so there is nothing to be kept, reviewed or trained on later.",
    },
    {
      title: "A person approves anything that leaves",
      body: "By default the assistant writes drafts. Sending an email, deleting a file or running a command asks you first.",
    },
    {
      title: "It can only reach what you allow",
      body: "File access is limited to the folders you name. Everything else on the machine is off limits, including its own program files.",
    },
    {
      title: "Everything is written down",
      body: "Every run keeps a full record of what was asked, what was done and what came back — stored on your machine, for your review.",
    },
    {
      title: "Your existing services stay yours",
      body: "If you connect Gmail or Outlook, mail moves between you and that provider exactly as it does today. We add no one new.",
    },
  ],

  note: {
    heading: "Where data does travel",
    body: "We would rather be precise than reassuring. If you connect a cloud mailbox, the assistant talks to that mailbox, so mail data reaches the provider that already holds your mail. Nothing goes to an AI company, and nothing goes to us.",
  },
};

/* --------------------------------------------------------------- company -- */

export const companyPage = {
  hero: {
    eyebrow: "Company",
    headline: "We started by asking local businesses what they actually needed.",
    sub: "OnPrem AI came out of a simple observation: the businesses with the most to gain from AI are often the ones who cannot send their documents to a cloud service.",
  },

  story: [
    "We began as a team of four software engineers at UW–Madison, working on a question that kept coming up: what would it take to run a genuinely useful assistant on hardware a small business already owns?",
    "The obstacle is that models small enough to run locally are less reliable than the ones in the cloud. Rather than accept that, we built a control layer around the model that catches its mistakes, and measured whether it worked. It did — the same model went from finishing 43% of tasks to 67%.",
    "To find out what people actually needed, we emailed around a hundred local businesses, met the ones who replied, and built with them rather than for them. That is still how we work.",
  ],

  values: [
    {
      title: "Measured, not asserted",
      body: "We test what we build and publish the numbers, including the ones that are less flattering.",
    },
    {
      title: "Precise about privacy",
      body: "We say exactly where data goes, including the places it does travel. Vague promises are worth nothing.",
    },
    {
      title: "Built with, not for",
      body: "Every deployment starts with watching how the work is really done, not with a feature list.",
    },
  ],
};

/* --------------------------------------------------------------- contact -- */

export const contact = {
  hero: {
    eyebrow: "Get in touch",
    headline: "Tell us what your team does twice a week.",
    sub: "That is usually the best first task. Send us two or three of them and we will show you the assistant doing them on your own material.",
  },
  expect: [
    { title: "A conversation, not a pitch", body: "Half an hour on how the work is done now." },
    { title: "A working demo", body: "We build a first version on your tasks and show you it running." },
    { title: "A straight answer", body: "If a local model is the wrong tool for what you need, we will say so." },
  ],
};
