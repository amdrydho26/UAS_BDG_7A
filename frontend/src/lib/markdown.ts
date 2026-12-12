export function escapeHtml(value: unknown): string {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function buildTable(lines: string[]): string {
  const clean = lines.filter((line) => !line.match(/^\|[-| :]+\|$/))
  const head = clean[0]
  if (!head) return ''

  const parseCells = (row: string) =>
    row
      .replace(/^\||\|$/g, '')
      .split('|')
      .map((cell) => cell.trim())

  const headers = parseCells(head)
    .map((cell) => `<th>${cell}</th>`)
    .join('')
  const rows = clean
    .slice(1)
    .map(
      (row) =>
        '<tr>' +
        parseCells(row)
          .map((cell) => `<td>${cell}</td>`)
          .join('') +
        '</tr>',
    )
    .join('')

  return `<div style="overflow-x:auto; margin: 10px 0;"><table style="margin:0;"><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table></div>`
}

export function parseMarkdown(markdown: string): string {
  let text = escapeHtml(markdown)

  // Models often emit <br> inside Markdown table cells.
  text = text.replace(/&lt;br\s*\/?&gt;/gi, '<br>')

  text = text.replace(/`([^`\n]+)`/g, '<code>$1</code>')
  text = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
  text = text.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')

  const lines = text.split('\n')
  const output: string[] = []
  const table: string[] = []
  const list: string[] = []
  let inTable = false

  const flushList = () => {
    if (!list.length) return
    output.push('<ul>' + list.map((item) => `<li>${item}</li>`).join('') + '</ul>')
    list.length = 0
  }

  for (const rawLine of lines) {
    const line = rawLine.trim()

    if (line.startsWith('|') && line.endsWith('|')) {
      flushList()
      inTable = true
      table.push(line)
      continue
    }

    if (inTable) {
      output.push(buildTable(table.splice(0)))
      inTable = false
    }

    const bullet = line.match(/^[-•]\s+(.*)$/)
    const heading = line.match(/^(#{2,4})\s+(.*)$/)

    if (bullet) {
      list.push(bullet[1])
    } else if (heading) {
      flushList()
      const tag = heading[1].length <= 3 ? 'h3' : 'h4'
      output.push(`<${tag}>${heading[2]}</${tag}>`)
    } else if (line) {
      flushList()
      output.push(`<p>${line}</p>`)
    } else {
      flushList()
    }
  }

  if (table.length) output.push(buildTable(table))
  flushList()

  return output.join('')
}
