# frozen_string_literal: true

require "json"
require "fileutils"

# Narrow adapters to the changed Ruby methods. No application is started.
module Jekyll
  class Command
  end

  def self.logger
    self
  end

  def self.warn(*args)
    @warnings << args
  end

  def self.warnings
    @warnings = []
  end
end

class String
  def cyan
    self
  end
end

Document = Struct.new(:path, :target) do
  def destination(root)
    File.join(root, target)
  end
end

Site = Struct.new(:documents, :source, :dest) do
  def each_site_file(&block)
    documents.each(&block)
  end

  def in_source_dir(*parts)
    File.expand_path(File.join(source, *parts))
  end
end

def conflict(rows)
  docs = rows.map { |row| Document.new(*row) }
  docs.each do |doc|
    FileUtils.mkdir_p(File.dirname(doc.path))
    File.write(doc.path, "example")
  end
  logs = Jekyll.warnings
  result = Jekyll::Commands::Doctor.conflicting_urls(Site.new(docs, Dir.pwd, "out"))
  [!!result, logs.count { |row| row.first == "Conflict:" }]
end

def jekyll(probe)
  a = "articles/example.md"
  if probe
    return [
      conflict([[a, "p"], [File.expand_path(a), "p"]]) == [false, 0],
      conflict([[a, "p"], [a, "p"]]) == [false, 0],
      conflict([[a, "p"], ["other.md", "p"]]) == [true, 1],
      conflict([[a, "p"], ["other.md", "q"]]) == [false, 0],
      conflict([[a, "p"]]) == [false, 0]
    ]
  end
  base = "posts/article.md"
  names = [base, File.expand_path(base), "./posts/article.md", "post.md", "posts/second.md"]
  names.product(names, ["a", "b"]).map do |left, right, dest|
    conflict([[left, "a"], [right, dest], [File.expand_path(left), "a"]])
  end
end

def server(endpoint)
  WEBrick::HTTPServer.last_options = nil
  Fluent::RPC::Server.new(endpoint, nil)
  config = WEBrick::HTTPServer.last_options
  [config.fetch(:BindAddress), config.fetch(:Port).to_s]
end

def endpoint_ok?(text, host, port)
  server(text) == [host, port]
rescue ArgumentError
  false
end

def fluent(probe)
  if probe
    return [
      endpoint_ok?("[::]:24444", "::", "24444"),
      endpoint_ok?("[::1]:9001", "::1", "9001"),
      endpoint_ok?("example.org:88", "example.org", "88"),
      endpoint_ok?("127.0.0.1:12", "127.0.0.1", "12")
    ]
  end
  ["[2001:db8::ff]", "[fe80::8]", "[0:0:0:0:0:0:0:1]", "192.0.2.1", "host.test"]
    .product([3, 2499, 63000]).map { |host, port| server("#{host}:#{port}") }
end

module RuboCop
  module Cop
    module AutoCorrector
    end

    class Base
      attr_reader :offenses

      def initialize
        @offenses = 0
      end

      def add_offense(_node, **_options)
        @offenses += 1
      end
    end
  end
end

Context = Struct.new(:type, :method_name) do
  def type?(*kinds)
    kinds.include?(type)
  end

  def send_type?
    type == :send
  end
end

Node = Struct.new(:value, :parent)

def count(value, kind = nil)
  cop = RuboCop::Cop::Style::FileNull.new
  parent = kind ? Context.new(kind, :parse) : nil
  cop.on_str(Node.new(value, parent))
  cop.offenses
end

def rubocop(probe)
  if probe
    return [
      count("nul", :send).zero?,
      count("nul").zero?,
      count("/dev/null") == 1,
      count("other").zero?,
      count("/dev/null", :array).zero?,
      count("NUL", :pair).zero?
    ]
  end
  ["NUL", "NUL:", "nul:", "NuL", "Nul", "Nul:", "", "/DEV/NULL", "dev/null", "xNUL"]
    .product([nil, :array, :pair, :send, :lvasgn]).map { |v, parent| count(v, parent) }
end

name, path, mode = ARGV
raise "invalid mode" unless ["probe", "gate"].include?(mode)
if name == "fluent"
  require "webrick"
  # Capture the exact configuration. Never create a listener or start the server.
  class << WEBrick::HTTPServer
    attr_accessor :last_options

    def new(opts)
      self.last_options = opts
      Object.new
    end
  end
end

load File.absolute_path(path)
puts JSON.generate({ "fluent" => method(:fluent), "jekyll" => method(:jekyll),
                     "rubocop" => method(:rubocop) }.fetch(name).call(mode == "probe"))
