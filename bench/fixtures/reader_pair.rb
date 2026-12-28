# frozen_string_literal: true

# Second experiment on reviewed Ruby files, in a different directory per program.
# Two pages are built together and share a single metadata file.
require "json"
require "fileutils"
require "tmpdir"

module SafeYAML
  def self.load_file(path)
    JSON.parse(File.binread(path))
  end
end

module Jekyll
  def self.logger
    self
  end
  def self.debug(*); end
  def self.warn(*); end

  class EntryFilter
    def initialize(*); end
    def symlink?(path)
      File.symlink?(path)
    end
  end
  # The regenerator dispatches file dependencies past this class.
  class Document; end
  Page = Struct.new(:relative_path) do
    def path
      File.expand_path(relative_path)
    end
    def destination(folder)
      File.join(folder, relative_path + ".html")
    end
    def asset_file?
      false
    end
    def data
      {}
    end
  end
end

Context = Struct.new(:registers)
Site = Struct.new(:pages, :regenerator, :data) do
  def incremental?
    true
  end
  def dest
    File.expand_path("public")
  end
  def theme
    nil
  end
  def config
    {"incremental" => true, "data_dir" => "_data"}
  end
  def in_source_dir(*parts)
    File.expand_path(File.join(*parts).sub(%r{^/$}, "."))
  end
end

def check(paths, texts)
  paths.zip(texts).each do |name, code|
    next if code.nil?
    FileUtils.mkdir_p(File.dirname(name))
    File.binwrite(name, code)
    load File.expand_path(name)
  end
  Dir.mkdir("_data")
  Dir.mkdir("public")
  pages = %w[catalog.md contact.md].map do |name|
    File.write(name, name)
    Jekyll::Page.new(name)
  end
  [1, 1, 2, 2].each_with_index.map do |price, cycle|
    if cycle.even?
      File.write("_data/item.json", JSON.generate("price" => price))
      File.utime(price, price, "_data/item.json")
    end
    site = Site.new(pages)
    site.regenerator = Jekyll::Regenerator.new(site)
    site.data = Jekyll::DataReader.new(site).read("_data")
    pending = pages.map { |p| !!site.regenerator.regenerate?(p) }
    pages.each_with_index do |page, i|
      next unless pending[i]
      output = "contact"
      if i.zero?
        data = site.data
        if data.respond_to?(:context=)
          data.context = Context.new({:page => {"path" => page.relative_path}})
        end
        item = data["item"]
        item = item.to_liquid if item.respond_to?(:to_liquid)
        output = item.fetch("price").to_s
      end
      File.write(page.destination(site.dest), output)
    end
    site.regenerator.write_metadata
    [*pending, File.read(pages[0].destination(site.dest))]
  end
end

# A new process per version prevents old Ruby class definitions from persisting.
# The parent does not load a submitted program. The reviewed driver supplies the files.
paths = %w[lib/jekyll/data_entry.rb lib/jekyll/data_hash.rb lib/jekyll/readers/data_reader.rb lib/jekyll/regenerator.rb]
STDOUT.sync = true
STDIN.each_line do |line|
  id, texts = JSON.parse(line)
  raise "file count" unless texts.size == paths.size
  Dir.mktmpdir("two-pages-") do |dir|
    pid = fork do
      Dir.chdir(dir)
      ENV["HOME"] = dir
      begin
        puts JSON.generate([id, check(paths, texts)])
      rescue SyntaxError, NameError, TypeError, ArgumentError, LocalJumpError => error
        warn error.full_message if id == "control" || id == "base"
        raise unless paths.any? do |path|
          error.message.include?(path) || error.backtrace.first.to_s.include?(path)
        end
        puts JSON.generate([id, error.class.name])
      end
    end
    raise "candidate failed" unless Process.wait2(pid).last.success?
  end
end
