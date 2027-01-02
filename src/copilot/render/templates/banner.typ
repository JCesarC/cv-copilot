// Banner CV: the header is on a band of color.
// One column, standard headings and no tables, so that an ATS reads it in order.
// `sys.inputs.cv` is JSON with the contact details and the document (copilot.render.pdf).
// `sys.inputs.palette` is JSON with the colors (copilot.render.palettes).

#let cv = json(bytes(sys.inputs.cv))
#let palette = json(bytes(sys.inputs.palette))
#let contact = cv.contact
#let accent = rgb(palette.accent)

#set document(title: contact.full_name + " - CV", author: contact.full_name, date: none)
#set page(paper: "us-letter", margin: (x: 1.9cm, top: 1.5cm, bottom: 1.5cm))
// Ligatures and hyphenation can change the words that a parser extracts.
#set text(
  font: "Libertinus Serif",
  size: 10.5pt,
  lang: cv.document.language,
  ligatures: false,
  hyphenate: false,
)
#set par(justify: false, leading: 0.6em, spacing: 0.7em)
#set list(marker: [•], indent: 0.2em, body-indent: 0.6em, spacing: 0.6em)

#show heading.where(level: 1): set text(size: 25pt, fill: white)
#show heading.where(level: 1): set block(below: 0.6em)
#show heading.where(level: 2): set text(size: 12pt, fill: accent)
#show heading.where(level: 2): set block(
  width: 100%,
  above: 1.4em,
  below: 0.8em,
  inset: (bottom: 0.35em),
  stroke: (bottom: 1.2pt + accent),
)
#show heading.where(level: 3): set text(size: 10.5pt, weight: "regular")
#show heading.where(level: 3): set block(above: 1em, below: 0.65em)

// The dates go in the same line of text, not in a second column. The box keeps them in one piece.
#let dated(body, period) = {
  body
  if period != none {
    h(1fr)
    box(text(fill: luma(70), period))
  }
}

#let without-scheme(url) = url.replace(regex("^https?://(www\.)?"), "").trim("/", at: end)

#block(
  width: 100%,
  fill: accent,
  outset: (x: 1.9cm, top: 1.5cm),
  inset: (bottom: 0.55cm),
  above: 0pt,
  below: 0.9em,
)[
#set text(fill: white)
= #contact.full_name

#if cv.document.headline != none {
  text(size: 13pt, weight: "semibold", cv.document.headline)
}

#(contact.email, contact.phone, contact.location).filter(it => it != none).join(" | ")

#if contact.links.len() > 0 {
  contact.links.map(it => [#it.label: #link(it.url, without-scheme(it.url))]).join(" | ")
}

#if cv.document.spoken_languages.len() > 0 {
  cv.document.spoken_languages.join(" | ")
}
]

#for section in cv.document.sections {
  heading(level: 2, section.heading)

  for entry in section.entries {
    let name = (
      if entry.title != none { strong(entry.title) },
      if entry.organization != none { entry.organization },
    ).filter(it => it != none)
    heading(
      level: 3,
      if name.len() > 0 { dated(name.join(", "), entry.period) } else { entry.period },
    )
    list(..entry.items.map(it => it.text))
  }

  if section.kind == "summary" {
    for item in section.items { par(item.text) }
  } else if section.items.any(it => it.label != none) {
    // One paragraph for each group of skills.
    for item in section.items {
      par({
        strong(item.label + ":")
        " "
        item.text
      })
    }
  } else if section.items.len() > 0 {
    list(..section.items.map(it => dated(it.text, it.period)))
  }
}
