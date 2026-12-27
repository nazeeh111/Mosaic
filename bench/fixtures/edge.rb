# frozen_string_literal: true

require "json"

mode, path = ARGV

if mode == "invalid"
  require "webrick"

  class << WEBrick::HTTPServer
    # Capture configuration only. Never listen for traffic.
    def new(*_args)
      Object.new
    end
  end

  module Fluent
    class ConfigError < StandardError
    end
  end

  load File.absolute_path(path)
  puts JSON.generate(["127.0.0.1", "*:24447"].map do |endpoint|
    begin
      Fluent::RPC::Server.new(endpoint, nil)
      false
    rescue Fluent::ConfigError
      true
    end
  end)
  exit
end

module RuboCop
  module Cop
    module AutoCorrector
    end

    class Base
      attr_accessor :processed_source
      attr_reader :hits

      def initialize
        @hits = []
      end

      def add_offense(node, **_options)
        @hits << node
      end
    end
  end
end

Parent = Struct.new(:type) do
  def type?(*kinds)
    kinds.include?(type)
  end
end

Literal = Struct.new(:value, :parent) do
  alias str_content value
end

Source = Struct.new(:ast)
SyntaxTree = Struct.new(:literals) do
  def each_descendant(type)
    raise ArgumentError unless type == :str

    literals.each
  end
end

def flags?(text, parent = nil, together = false)
  node = Literal.new(text, parent && Parent.new(parent))
  literals = together ? [Literal.new("/dev/null", nil), node] : [node]
  cop = RuboCop::Cop::Style::FileNull.new
  cop.processed_source = Source.new(SyntaxTree.new(literals))
  cop.on_new_investigation if cop.respond_to?(:on_new_investigation)
  literals.each { |value| cop.on_str(value) }
  cop.hits.include?(node)
end

checks = {
  "argument" => -> { !flags?("nul", :send) },
  "literal" => -> { !flags?("nul") },
  "unix" => -> { flags?("/dev/null") },
  "unrelated" => -> { !flags?("other") },
  "array" => -> { !flags?("/dev/null", :array) },
  "pair" => -> { !flags?("NUL", :pair) }
}

begin
  load File.absolute_path(path)
rescue SyntaxError
  if mode == "probe"
    puts JSON.generate(checks.transform_values { false })
    exit(0)
  end
  exit(1)
end

case mode
when "probe"
  puts JSON.generate(checks.transform_values(&:call))
when "alone"
  exit(flags?("NUL") ? 1 : 0)
when "together"
  exit(flags?("NUL", nil, true) ? 0 : 1)
else
  raise ArgumentError
end
