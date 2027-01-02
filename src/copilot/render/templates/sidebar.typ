// Sidebar CV: contact, skills and studies on a band of color at the left.
// Two columns (ADR 0028). The name goes first, then the whole sidebar and then the whole main column.
// `sys.inputs.cv` is JSON with the contact details and the document (copilot.render.pdf).
// `sys.inputs.palette` is JSON with the colors (copilot.render.palettes).

#let cv = json(bytes(sys.inputs.cv))
#let palette = json(bytes(sys.inputs.palette))
#let contact = cv.contact
#let doc = cv.document
#let words = if doc.language == "es" { (contact: "Contacto", languages: "Idiomas") } else { (contact: "Contact", languages: "Languages") }
#set document(title: contact.full_name + " - CV", author: contact.full_name, date: none)
#let without-scheme(url) = url.replace(regex("^https?://(www\.)?"), "").trim("/", at: end)
#let is-side(s) = s.entries.len() == 0 and s.kind != "summary"
#let details = (contact.email, contact.phone, contact.location).filter(it => it != none)
#let ink = rgb("#2b2b2b")
#let sand = rgb(palette.side)
#let soft = rgb("#4a4a4a")
#set page(paper: "us-letter", margin: (x: 1.5cm, y: 1.6cm), background: place(top + left, dx: 0.8cm, rect(width: 6.1cm, height: 100%, fill: sand)))
#set text(font: "Lato", size: 10.2pt, fill: ink, lang: doc.language, ligatures: false, hyphenate: false)
#set par(leading: 0.6em, spacing: 0.75em)
#show regex("[\p{L}\d]+(-[\p{L}\d]+)+"): it => box(it)

#set list(marker: [•], indent: 0em, body-indent: 0.5em, spacing: 0.55em)
#show heading.where(level: 1): set text(font: "Poppins", size: 30pt, weight: "bold")
#show heading.where(level: 1): set block(below: 0.45em)
#show heading.where(level: 2): set text(font: "Poppins", size: 11.5pt, weight: "bold")
#show heading.where(level: 2): set block(above: 0em, below: 0.75em)
#show heading.where(level: 3): set text(size: 10.4pt, weight: "regular")
#show heading.where(level: 3): set block(above: 1.1em, below: 0.6em)
// A line at the left with a dot at its top.
#let rail(body) = block(width: 100%, above: 1.9em, inset: (left: 0.85em, bottom: 0.2em), stroke: (left: 0.8pt + ink), {
  place(top + left, dx: -0.85em - 2.2pt, dy: 0.15em, circle(radius: 2.2pt, fill: white, stroke: 0.8pt + ink))
  body
})
#let main = {
  for s in doc.sections.filter(s => not is-side(s)) {
    rail({
      heading(level: 2, s.heading)
      for item in s.items { par(item.text) }
      for e in s.entries {
        heading(level: 3, {
          if e.title != none { strong(e.title) }
          if e.organization != none { [, #e.organization] }
          linebreak()
          text(size: 9.4pt, fill: soft, e.period)
        })
        list(..e.items.map(it => it.text))
      }
    })
  }
}
#let side = {
  rail({
    heading(level: 2, words.contact)
    for d in details { par(d) }
    for l in contact.links { par({ strong(l.label + ":"); linebreak(); box(link(l.url, without-scheme(l.url))) }) }
  })
  for s in doc.sections.filter(is-side) {
    rail({
      heading(level: 2, s.heading)
      for item in s.items {
        if item.label != none { par[*#item.label:* #item.text] } else {
          par({ item.text; if item.period != none { linebreak(); text(size: 9.2pt, fill: soft, item.period) } })
        }
      }
    })
  }
  if doc.spoken_languages.len() > 0 { rail({ heading(level: 2, words.languages); for l in doc.spoken_languages { par(l) } }) }
}
#block(inset: (left: 6.05cm), below: 2.2em, {
  [= #contact.full_name]
  if doc.headline != none { text(size: 13pt, fill: soft, doc.headline) }
})
#grid(columns: (4.9cm, 1fr), column-gutter: 1.15cm, grid.cell(x: 1, y: 0, main), grid.cell(x: 0, y: 0, side))
