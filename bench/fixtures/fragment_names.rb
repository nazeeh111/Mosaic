# frozen_string_literal: true
# Exercise document lookup through the pinned Jekyll Drop implementation.
require "json"
require "forwardable"

module Liquid
  class Drop
    def self.invokable?(key)
      public_method_defined?(key)
    end
  end
end

require_relative "./lib/jekyll/drops/drop"
require_relative "./lib/jekyll/drops/document_drop"
require_relative "./lib/jekyll/document"

def observe(path, title)
  doc = Jekyll::Document.allocate
  doc.instance_variable_set(:@path, path)
  doc.instance_variable_set(:@extname, File.extname(path))
  doc.instance_variable_set(:@data, "title" => title)
  doc.instance_variable_set(:@relative_path, path.sub(%r!^site/!, ""))
  page = doc.to_liquid
  [page["name"], page["title"], page["path"], doc.basename, doc.basename_without_ext]
end

if ARGV.fetch(0) == "probe"
  p = observe("site/_posts/2020-01-04-entry.md", "Article")
  q = observe("site/_docs/templates/ref.html", "docs")
  puts JSON.generate([p[0] == "2020-01-04-entry.md", q[0] == "ref.html",
                      p[1] == "Article", q[2] == "_docs/templates/ref.html",
                      p[3] == "2020-01-04-entry.md", q[4] == "ref"])
else
  dirs = ["_posts", "_drafts", "_samples/a", "wiki/sub"]
  files = ["2021-02-01-hi.md", "two.parts.html", "space here.markdown", "π.md", "plain"]
  puts JSON.generate(dirs.product(files).map { |dir, f| observe("site/#{dir}/#{f}", dir) })
end
