# frozen_string_literal: true

# Only errors traceable to a tested Ruby file count as failed behavior.
require "json"

def rejected(error)
  paths = ["lib/jekyll/regenerator.rb", "lib/jekyll/readers/data_reader.rb"]
  raise error unless paths.any? do |p|
    error.message.include?(p) || error.backtrace.first.to_s.include?(p)
  end
  warn error.class.name
  false
end

def exercise(action, changed)
  experiment("docs/people.yml", action) == [true, false, changed, false]
rescue NoMethodError, NameError, TypeError, ArgumentError, LocalJumpError => error
  rejected(error)
end

begin
  require_relative "build_fixture"
  used = exercise(:modify, true)
  unused = exercise(:unrelated, false)
rescue SyntaxError, NameError => error
  used = unused = rejected(error)
end

puts JSON.generate("rebuild_reader" => used, "skip_nonreader" => unused)
