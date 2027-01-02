# frozen_string_literal: true

# /llms-full.txt: the site's pages as one markdown file, for a reader that takes one file rather than many pages.
#
# Built when the site is, from the same sources, so it cannot drift. The pages in _data/positioning.yml's index come first, in its
# order, then the rest by path. What it leaves out is in _config.yml (`llms_full.exclude`: a url, or a prefix ending in `*`), and the
# file itself names those pages with their links. Links are absolute, Liquid is rendered, front matter is dropped.
module LlmsFull
  PATH = "llms-full.txt"

  module_function

  def excluded?(url, patterns)
    patterns.any? { |p| p.end_with?("*") ? url.start_with?(p.chomp("*")) : url == p }
  end

  def markdown_pages(site)
    ext = site.config["markdown_ext"].split(",").map { |e| ".#{e.strip}" }
    site.pages.select { |p| ext.include?(File.extname(p.name)) && p.data["title"] }
  end

  def ordered(site, pages)
    index = (site.data.dig("positioning", "pages") || []).flat_map { |g| g["items"].map { |i| i["url"] } }
    pages.sort_by { |p| [p.url == "/" ? -1 : (index.index(p.url) || index.length), p.url] }
  end

  # The page's markdown as the site renders it, before it becomes HTML.
  def text(site, page, payload)
    payload["page"] = page.to_liquid
    info = { :registers => { :site => site, :page => payload["page"] }, :strict_filters => false, :strict_variables => false }
    body = site.liquid_renderer.file("llms-full/#{page.relative_path}").parse(page.content).render!(payload, info)
    base = site.config["url"].to_s + site.config["baseurl"].to_s
    # Links to other pages are already site-absolute here (jekyll-relative-links ran); a link inside the page gets the page's url.
    body.gsub("](/", "](#{base}/").gsub("](#", "](#{base}#{page.url}#").strip
  end

  def build(site, payload)
    base = site.config["url"].to_s + site.config["baseurl"].to_s
    patterns = site.config.dig("llms_full", "exclude") || []
    left_out, kept = markdown_pages(site).partition { |p| excluded?(p.url, patterns) }
    bodies = ordered(site, kept).map { |p| [p, text(site, p, payload)] }

    out = +"# Aouda: the documentation in one file\n\n> #{site.data.dig("positioning", "paragraph")}\n\n"
    out << "Each page starts with a line `===== <url> =====`. The short index is #{base}/llms.txt.\n\n## Contents\n\n"
    bodies.each { |p, t| out << "- [#{p.data["title"]}](#{base}#{p.url}) (#{(t.bytesize / 1024.0).ceil} KB)\n" }
    out << "\nLeft out, read on the site:\n\n"
    ordered(site, left_out).each { |p| out << "- [#{p.data["title"]}](#{base}#{p.url})\n" }
    bodies.each { |p, t| out << "\n===== #{base}#{p.url} =====\n\n#{t}\n" }
    out
  end
end

Jekyll::Hooks.register :site, :pre_render do |site, payload|
  page = Jekyll::PageWithoutAFile.new(site, site.source, "", LlmsFull::PATH)
  page.data.merge!("layout" => nil, "render_with_liquid" => false, "nav_exclude" => true, "search_exclude" => true)
  page.content = LlmsFull.build(site, payload.dup)
  site.pages << page
end
