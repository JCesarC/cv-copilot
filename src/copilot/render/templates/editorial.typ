// Editorial CV: a soft header, and skills and studies in a narrow column at the right.
// Two columns (ADR 0028). The header goes first, then the whole main column and then the whole narrow one.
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
#let ink = rgb("#2f2b2b")
#let blush = rgb(palette.tint)
#let accent = rgb(palette.accent)
#set page(paper: "us-letter", margin: (x: 1.7cm, y: 1.5cm))
#set text(font: "Lato", size: 10.2pt, fill: ink, lang: doc.language, ligatures: false, hyphenate: false)
#set par(leading: 0.62em, spacing: 0.8em)
#show regex("[\p{L}\d]+(-[\p{L}\d]+)+"): it => box(it)

#set list(marker: [•], indent: 0em, body-indent: 0.5em, spacing: 0.58em)
#show heading.where(level: 1): set text(font: "Poppins", size: 34pt, weight: "light")
#show heading.where(level: 1): set block(below: 0.55em)
#show heading.where(level: 2): set text(font: "Poppins", size: 11.5pt, weight: "semibold", fill: accent)
#show heading.where(level: 2): set block(above: 1.5em, below: 0.8em)
#show heading.where(level: 3): set text(size: 10pt, weight: "regular")
#show heading.where(level: 3): set block(above: 1.1em, below: 0.6em)
#let hair = 0.6pt + rgb(palette.side)
#block(width: 100%, fill: blush, outset: (x: 1.7cm, top: 1.5cm), inset: (bottom: 0.5cm), stroke: (bottom: 0.8pt + accent), below: 1.6em, {
  [= #contact.full_name]
  if doc.headline != none { text(font: "Poppins", size: 12pt, weight: "semibold", fill: accent, doc.headline) }
  v(0.35em)
  par(details.join("   |   "))
  if contact.links.len() > 0 { par(contact.links.map(l => [#l.label: #link(l.url, without-scheme(l.url))]).join("   |   ")) }
})
#let main = {
  for s in doc.sections.filter(s => not is-side(s)) {
    heading(level: 2, s.heading)
    for item in s.items { par(item.text) }
    for e in s.entries {
      heading(level: 3, {
        if e.title != none { strong(e.title) }
        linebreak()
        text(size: 9.6pt, style: "italic", fill: accent, (e.organization, e.period).filter(x => x != none).join(" | "))
      })
      list(..e.items.map(it => it.text))
    }
  }
}
#let side = {
  let first = true
  for s in doc.sections.filter(is-side) {
    if not first { block(above: 1.3em, below: 0pt, line(length: 100%, stroke: hair)) }
    first = false
    heading(level: 2, s.heading)
    for item in s.items {
      if item.label != none { par({ strong(item.label + ":"); linebreak(); item.text }) } else {
        par({ item.text; if item.period != none { linebreak(); text(size: 9.4pt, style: "italic", fill: accent, item.period) } })
      }
    }
  }
  if doc.spoken_languages.len() > 0 { block(above: 1.3em, below: 0pt, line(length: 100%, stroke: hair)); heading(level: 2, words.languages); for l in doc.spoken_languages { par(l) } }
}
#grid(columns: (1fr, 5.6cm), column-gutter: 0pt, grid.cell(inset: (right: 0.6cm), main), grid.cell(inset: (left: 0.6cm), stroke: (left: hair), side))
