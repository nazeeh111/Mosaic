# frozen_string_literal: true
# Exercise a real reader, filesystem timestamps and a fresh regenerator per build.
require "json"
require "fileutils"
module SafeYAML
  def self.load_file(path)
    JSON.parse(File.read(path))
  end
end
module Jekyll
  def self.logger
    self
  end
  def self.debug(*args); end
  def self.warn(*args); end
  class EntryFilter
    def initialize(site); end
    def symlink?(path)
      File.symlink?(path)
    end
  end
  class Page
    def data
      {}
    end
    def asset_file?
      false
    end
    def relative_path
      "home.md"
    end
    def path
      File.expand_path(relative_path)
    end
    def destination(dest)
      File.join(dest, "index.html")
    end
  end
  class Document; end
end
# Upstream introduces two extra classes. Only its control checkout has them.
%w[data_entry data_hash].each do |name|
  require_relative "./lib/jekyll/#{name}" if File.file?("lib/jekyll/#{name}.rb")
end
require_relative "./lib/jekyll/readers/data_reader"
require_relative "./lib/jekyll/regenerator"

class TestSite
  attr_reader :source, :dest, :regenerator, :config, :pages, :data
  def initialize
    @source = Dir.pwd
    @config = {"data_dir" => "_data", "incremental" => true}
    @dest = File.join(source, "_site")
    @pages = [Jekyll::Page.new]
    @regenerator = Jekyll::Regenerator.new(self)
    @data = Jekyll::DataReader.new(self).read("_data")
  end
  def theme
    nil
  end
  def incremental?
    true
  end
  def in_source_dir(*paths)
    File.expand_path(File.join(*paths).sub(%r!^/$!, "."), source)
  end
end

Registers = Struct.new(:registers)
def build(key, dependent)
  site = TestSite.new
  changed = !!site.regenerator.regenerate?(site.pages.first)
  if changed && dependent
    data = site.data
    data.context = Registers.new({:page => {"path" => "home.md"}}) if data.respond_to?(:context=)
    value = key.reduce(data) { |obj, segment| obj && obj[segment] }
    value.to_liquid if value.respond_to?(:to_liquid)
  end
  site.regenerator.write_metadata
  changed
end

def experiment(name, action)
  root = "build-#{Dir.glob('build-*').length}"
  Dir.mkdir(root)
  Dir.chdir(root) do
    path = "_data/#{name}"
    FileUtils.mkdir_p(File.dirname(path))
    Dir.mkdir("_site")
    File.write("_site/index.html", "first")
    File.write("home.md", "source")
    File.write(path, '{"date":1}')
    File.utime(10, 10, path)
    key = name.sub(/\.[^.]+$/, "").split("/")
    run = -> { build(key, action != :unrelated) }
    first, stable = run.call, run.call
    case action
    when :modify, :unrelated
      File.write(path, '{"date":2}')
      File.utime(20, 20, path)
    when :page
      File.utime(50, 50, "home.md")
    when :remove
      File.delete(path)
    when :add
      File.write("_data/second.json", '{"another":1}')
    end
    [first, stable, run.call, run.call]
  end
end

if ARGV.fetch(0) == "probe"
  a = experiment("amyspark.yml", :modify)
  b = experiment("unchanged.yml", :none)
  c = experiment("basic.json", :page)
  puts JSON.generate([a[0], !a[1], a[2], !a[3], !b[2], c[2]])
else
  files = ["docs/people.yml", "data.json", "mix.yaml", "items/sub/deep.json"]
  puts JSON.generate(files.product([:modify, :remove, :add, :none, :page, :unrelated]).map { |args| experiment(*args) })
end
