/**
 * Every word and number on the site, in one file.
 *
 * Components are layout; this is content. Figures live beside the method that
 * produced them so nobody quotes one without the other.
 *
 * House rule for the copy: say what the product DOES. "Runs on hardware you
 * already own" rather than "no cloud"; "your work stays on your machines"
 * rather than "nothing is sent". A page written in negatives sells the thing
 * it is arguing against, because that is the thing it keeps naming.
 *
 * The three claims are free, unlimited and private, and each has to be
 * literally true: the assistant is open source and costs nothing to run, it
 * has every request available to it, and the model runs on your own hardware.
 */

export const company = {
  name: "OnPrem AI",
  what: "Free, unlimited, private AI for your business.",
  email: "hello@onprem.ai",
  repo: "https://github.com/SMalshe/Final-Agent-8B",
};

export const nav = [
  { label: "Product", href: "/product" },
  { label: "Applications", href: "/applications" },
  { label: "Security", href: "/security" },
  { label: "Company", href: "/company" },
];

/* ------------------------------------------------------------------ home -- */

export const home = {
  hero: {
    kicker: "OnPrem AI",
    headline: "Free. Unlimited. Private.",
    sub: "An AI assistant that works your email, calendar and documents — running on hardware you already own, for as much as you want to use it, with your work staying on your machines.",
    primary: { label: "Request a demo", href: "/contact" },
    secondary: { label: "See how it works", href: "/product" },
  },

  /** One claim per panel, alternating ground. Each is a fact, not a slogan. */
  panels: [
    {
      id: "free",
      word: "Free",
      headline: "Yours to run, for the cost of electricity.",
      body: "The assistant is open source and runs on your own machine. You own the software, you own the hardware it runs on, and using it every day costs you what the machine costs to keep on.",
      points: [
        "Open source, yours to keep and inspect",
        "Runs on hardware you already own",
        "Everyone on your team can use it",
      ],
      figure: { value: "$0", caption: "to run, per message" },
      tone: "dark",
    },
    {
      id: "unlimited",
      word: "Unlimited",
      headline: "Use it as much as you like.",
      body: "Every request is available to you, all month, at full speed. The only ceiling is the machine it runs on — and that machine is yours to make as fast as you want.",
      points: [
        "Every request included, all month",
        "Full speed during your busiest weeks",
        "Install it on as many machines as you like",
      ],
      // The infinity glyph occupies far less of its em box than a digit, so it
      // needs a multiplier to look the same size as $0 and 100%.
      figure: { value: "∞", caption: "requests per month", scale: 1.45 },
      tone: "light",
    },
    {
      id: "private",
      word: "Private",
      headline: "Your work stays on your machines.",
      body: "The model itself runs on your hardware, so your documents are read and written where they already live. Privacy here is a property of the architecture rather than a promise in a policy.",
      points: [
        "Every word generated on your own machine",
        "Your documents stay where they already are",
        "You approve anything that gets sent",
      ],
      figure: { value: "100%", caption: "of your work stays on site" },
      tone: "dark",
    },
  ],

  proof: {
    kicker: "Independently scored",
    headline: "And it finishes the work.",
    body: "We built a control layer that checks the model's actions before they run and verifies the result afterwards, then tested it blind across 240 runs. With it, the assistant completed 67% of tasks — a third more than the same model reached alone.",
    bars: [
      { name: "With our control layer", detail: "80 of 120 tasks", value: 66.7, emphasis: true },
      { name: "Model alone", detail: "52 of 120 tasks", value: 43.3, emphasis: false },
    ],
    method:
      "120 paired scenarios, 240 runs, order-balanced, graded blind. A task counted only if the finished state was correct. Same model and tools on both sides.",
  },

  steps: {
    kicker: "Working together",
    headline: "How a first build would go.",
    body: "The software is free and finished enough to use. What we would add is the part that makes it fit the specific work your team repeats.",
    items: [
      {
        title: "Learn the work",
        body: "A short session on the tasks your team repeats — the reports, the scheduling, the follow-ups.",
      },
      {
        title: "Build the assistant",
        body: "Connect it to the tools you already use, and teach it your formats, names and rules.",
      },
      {
        title: "Install it on your hardware",
        body: "It runs in your office, and we would keep shaping it as the work changes.",
      },
    ],
  },

  closing: {
    heading: "See it run on your own work.",
    body: "Send us two or three tasks your team repeats. We will show you the assistant doing them.",
    cta: { label: "Request a demo", href: "/contact" },
  },
};

/* --------------------------------------------------------------- product -- */

export const product = {
  hero: {
    kicker: "The product",
    headline: "It does the work, and shows you as it goes.",
    sub: "It reads your mail, checks your calendar, writes the file, and tells you what it did — one plain sentence per step, with your approval on anything that gets sent.",
  },

  does: [
    {
      title: "Email",
      body: "Reads and searches your inbox, drafts replies, and writes the follow-up you keep meaning to send. Drafts wait in your mailbox for you to send them.",
    },
    {
      title: "Calendar",
      body: "Finds free time, books meetings and moves them. It reads several calendars at once and answers as if they were one.",
    },
    {
      title: "Documents",
      body: "Builds real PowerPoint and Excel files you can open, edit and send — with live formulas in the spreadsheets it writes.",
    },
    {
      title: "Your files",
      body: "Point it at a folder and it reads, sorts and writes inside it, working within exactly the folders you choose.",
    },
  ],

  reliability: {
    kicker: "Why it finishes",
    headline: "A control layer between the model and your tools.",
    body: "Every action the assistant takes passes through code that checks it first and confirms the result afterwards. That is what turns a model running on an office machine into something that completes real work.",
    points: [
      {
        title: "It corrects the details itself",
        body: "Field names, date formats and output structure are put right in ordinary code, so the model's attempts go on the work instead.",
      },
      {
        title: "It asks when something looks off",
        body: "If an action looks different from what you asked for, it raises the question once before going ahead.",
      },
      {
        title: "It checks its own work",
        body: "Before it reports back, it re-reads your request against what actually happened.",
      },
      {
        title: "It improves with use",
        body: "It reviews its own history and adjusts its settings, keeping a change when the runs that follow go better.",
      },
    ],
  },

  app: {
    kicker: "The app",
    headline: "You can see everything it does.",
    body: "It is a desktop app you open like any other. Each step appears in plain English while it happens, anything that sends or deletes asks you first, and every run is logged on your machine.",
    facts: [
      "Runs as a normal desktop application on Mac and Windows",
      "Each step shown in plain language as it happens",
      "Your approval on anything that gets sent or deleted",
      "A full record of every run, kept on your machine",
    ],
  },

  specs: [
    ["Runs on", "A recent laptop or a small office server"],
    ["Needs", "About 6 GB of disk for the model"],
    ["Speed", "Seconds per step — a short task takes a minute or two"],
    ["Connects to", "Gmail, Outlook, Google Calendar, Microsoft 365, local folders"],
    ["Cost to run", "The electricity the machine uses"],
    ["Your data", "Stays on your machines and with the services you connect"],
  ],
};

/* ------------------------------------------------------------- solutions -- */

export const solutions = {
  hero: {
    kicker: "Applications",
    headline: "The work this is built to take on.",
    sub: "These are the jobs the assistant is designed for — ordinary, repeated office work that a small business does every week. Each one is something it can be pointed at.",
  },

  industries: [
    {
      title: "Professional services",
      body: "Client updates, meeting notes turned into follow-ups, recurring reports — quick work that is easy to let slide.",
      examples: [
        "Turn a meeting into a summary and a follow-up email",
        "Assemble the monthly client report",
        "Chase the outstanding items",
      ],
    },
    {
      title: "Property and workspace",
      body: "Bookings, tenant questions, schedules and the paperwork attached to them.",
      examples: [
        "Answer availability questions from the calendar",
        "Prepare the weekly occupancy sheet",
        "Draft renewal reminders",
      ],
    },
    {
      title: "Clinics and practices",
      body: "Confidential work that needs to stay inside the practice, handled on the practice\u2019s own machines.",
      examples: [
        "Sort and file incoming documents",
        "Draft routine correspondence",
        "Prepare schedules for the week",
      ],
    },
    {
      title: "Finance and back office",
      body: "Numbers that live in spreadsheets and have to end up in a document someone reads.",
      examples: [
        "Pull figures into the standard deck",
        "Reconcile a sheet against emailed statements",
        "Produce the recurring summary",
      ],
    },
  ],

  custom: {
    kicker: "Built to fit",
    headline: "If it has a way in, it can be connected.",
    body: "The assistant already speaks to mail, calendars and folders. The work of a deployment is the rest: shaping it around your formats and rules, and building connections to the software your industry runs on.",
    points: [
      "Your formats, your names, your house style",
      "Rules for what it handles alone and what comes to a person",
      "New connections to the systems you already run",
      "Changes as your process changes",
    ],
  },
};

/* -------------------------------------------------------------- security -- */

export const security = {
  hero: {
    kicker: "Security",
    headline: "Private by architecture.",
    sub: "The model runs on your hardware, so your work is read and written where it already lives. That is a property of how the system is built rather than a policy we agree to keep.",
  },

  points: [
    {
      title: "The model runs on your machine",
      body: "Every word the assistant produces is generated on hardware you own and control, inside your own network.",
    },
    {
      title: "Your documents stay yours",
      body: "The files it reads and writes remain on your machines, under your existing backup, access and retention rules.",
    },
    {
      title: "You approve anything that leaves",
      body: "By default the assistant prepares drafts. Sending an email, deleting a file or running a command comes to you first.",
    },
    {
      title: "It works inside the folders you choose",
      body: "You name the folders it may use, and that is exactly where it operates.",
    },
    {
      title: "Everything is written down",
      body: "Every run keeps a full record of what was asked, what was done and what came back — stored on your machine, for your review.",
    },
    {
      title: "Your existing services stay yours",
      body: "Connect Gmail or Outlook and mail moves between you and that provider exactly as it does today.",
    },
  ],

  note: {
    heading: "What connects to what",
    body: "We would rather be precise than vague. The assistant talks to the services you connect it to — if that is your Outlook mailbox, it speaks to Outlook, the same way your mail client does. Everything else stays on the machine it runs on.",
  },
};

/* --------------------------------------------------------------- company -- */

export const companyPage = {
  hero: {
    kicker: "Company",
    headline: "We started by asking local businesses what they needed.",
    sub: "The businesses with the most to gain from AI are often the ones whose documents need to stay in the building. We built the software first, and we are looking for the first offices to put it in.",
  },

  story: [
    "We began as a team of four software engineers at UW–Madison, working on a question that kept coming up: what would it take to run a genuinely useful assistant on hardware a small business already owns?",
    "The answer turned out to be a control layer around the model — code that checks each action before it runs and verifies the result afterwards. We measured it blind across 240 runs, and it took the same model from finishing 43% of tasks to 67%.",
    "To find out what people actually needed, we emailed around a hundred local businesses and met the ones who replied — a coworking operator, among others — and shaped the product around what they described. The software is built and measured. What comes next is putting it into its first offices, which is the part we are looking for now.",
  ],

  values: [
    {
      title: "Measured, not asserted",
      body: "We test what we build and publish the numbers, including the ones that are less flattering.",
    },
    {
      title: "Precise about privacy",
      body: "We say exactly where data goes and what talks to what, so you can check our claims against the system.",
    },
    {
      title: "Built with, not for",
      body: "A build starts with watching how the work is really done, rather than with a feature list.",
    },
  ],
};

/* --------------------------------------------------------------- contact -- */

export const contact = {
  hero: {
    kicker: "Get in touch",
    headline: "Tell us what your team does twice a week.",
    sub: "That is usually the best first task. Send us two or three of them and we will show you the assistant doing them on your own material.",
  },
  expect: [
    { title: "A conversation, not a pitch", body: "Half an hour on how the work is done now." },
    { title: "A working demo", body: "We will build a first version on your tasks and show you it running." },
    {
      title: "A straight answer",
      body: "We will tell you plainly which of your tasks this suits best.",
    },
  ],
};
