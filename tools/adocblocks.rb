# Copyright 2026 Eclipse Foundation
#
# This repository and the accompanying materials are made available under
# the terms of the Eclipse Public License 2.0 which accompanies this
# distribution, and is available at https://www.eclipse.org/legal/epl-2.0/
#
# AI Disclosure: This repository was largely AI-generated. The AI-generated
# portions are made available under CC0-1.0 and not subject to the
# repository's licence. The human contributor has reviewed and verified
# that the content is correct.
#
# SPDX-License-Identifier: EPL-2.0 AND CC0-1.0
# Assisted-by: Anthropic CLAUDE
# Walks an Asciidoctor document and prints its blocks as JSON (one array), for tools/adocblocks.py.
#
#   ruby adocblocks.rb <master.adoc> [attribute=value ...]
#
# The master document is loaded whole (with its include::s), so cross-references resolve as in the published
# manual; each block records the file and line it came from (sourcemap). Per block:
#   kind     heading | paragraph | term | list_item | code | table_caption | table_header | table_row | figure_caption
#   section  the enclosing section's title (HTML)      anchor  the section's ID
#   container the admonition's name, inside an admonition
#   file, line
#   source   the raw AsciiDoc of the block (for a table row, the cells' raw text; see cells)
#   html     the converted inline content (for a table row, the cells' HTML)
#   cells    (table rows) [{source, html, colspan, rowspan}] for the cells that start in this row
require 'asciidoctor'
require 'json'

master = ARGV.shift
attrs = {}
ARGV.each { |a| k, v = a.split('=', 2); attrs[k] = v || '' }
doc = Asciidoctor.load_file(master, safe: :unsafe, sourcemap: true, attributes: attrs)

$doc = doc
$out = []

def add(kind, node, ctx, source, html, extra = {})
  loc = node.respond_to?(:source_location) ? node.source_location : nil
  $out << { kind: kind, section: ctx[:section], anchor: ctx[:anchor], container: ctx[:container],
            file: loc&.file, line: loc&.lineno, source: source, html: html }.merge(extra)
end

def raw_text(item)
  item.instance_variable_get(:@text) || ''
end

def cell_info(cell)
  html = cell.style == :asciidoc ? cell.content : Array(cell.content).join("\n\n")
  source = cell.instance_variable_get(:@text)
  source = cell.inner_document.reader.source_lines.join("\n") if source.nil? && cell.style == :asciidoc rescue source
  { source: source || '', html: html, colspan: cell.colspan || 1, rowspan: cell.rowspan || 1,
    style: cell.style.to_s }
end

def walk(node, ctx)
  node.blocks.each do |b|
    # Once loaded, the document keeps only the attributes of its header; set the ones defined in its body again, in
    # order, as Asciidoctor itself does when it converts a block.
    $doc.playback_attributes(b.attributes)
    case b.context
    when :section
      c = ctx.merge(section: b.title, anchor: b.id)
      add('heading', b, c, b.instance_variable_get(:@title), b.title)
      walk(b, c)
    when :paragraph
      add('paragraph', b, ctx, b.lines.join("\n"), b.content)
    when :ulist, :olist
      b.items.each do |it|
        add('list_item', it, ctx, raw_text(it), it.text)
        walk(it, ctx)
      end
    when :dlist
      b.items.each do |terms, dd|
        terms.each { |t| add('term', t, ctx, raw_text(t), t.text) }
        next unless dd
        add('paragraph', dd, ctx, raw_text(dd), dd.text) if dd.text?
        walk(dd, ctx)
      end
    when :admonition
      walk(b, ctx.merge(container: (b.attr 'name')))
    when :listing, :literal
      add('code', b, ctx, b.source, b.source)
    when :table
      add('table_caption', b, ctx, b.instance_variable_get(:@title), b.title) if b.title?
      [[:head, b.rows.head], [:body, b.rows.body], [:foot, b.rows.foot]].each do |part, rows|
        rows.each do |row|
          cells = row.map { |cell| cell_info(cell) }
          header = part == :head || cells.all? { |c| c[:style] == 'header' }
          add(header ? 'table_header' : 'table_row', b, ctx, nil, nil, cells: cells)
        end
      end
    when :image
      add('figure_caption', b, ctx, b.instance_variable_get(:@title), b.title) if b.title?
    when :page_break, :thematic_break, :pass, :comment
      next
    else
      walk(b, ctx) if b.blocks?
    end
  end
end

walk(doc, { section: '', anchor: '', container: nil })
puts JSON.generate($out)
