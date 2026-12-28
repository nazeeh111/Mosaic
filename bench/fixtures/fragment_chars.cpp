#include <array>
#include <iostream>
#include <list>
#include <string>
#include <vector>
#include <fmt/ranges.h>

template <typename Range>
std::string probe(const std::string& spec, const Range& chars) {
  try {
    return fmt::format(fmt::runtime(spec), chars);
  } catch (const fmt::format_error&) {
    return "<invalid>";
  }
}

void record(const std::string& value) {
  for (unsigned char ch : value) std::cout << int(ch) << '.';
  std::cout << '|';
}

int main(int argc, char** argv) {
  std::vector<char> chars{'H', '\t', 'l', 'l', 'o'};
  if (std::string(argv[1]) == "probe") {
    bool upstream = argc == 3;
    std::cout << std::boolalpha << '['
              << (probe("{:s}", chars) == (upstream ? "\"H\tllo\"" : "H\tllo")) << ','
              << (probe("{:?s}", chars) == "\"H\\tllo\"") << ','
              << (probe("{:s}", std::vector<char>()) == (upstream ? "\"\"" : "")) << ','
              << (probe("{}", std::vector<int>{1, 2}) == "[1, 2]") << ','
              << (probe("{}", std::vector<char>{'a'}) == "['a']") << ']';
    return 0;
  }
  for (std::string s : {"", "a", "ab", "z y", "a\nb", "'b'", "\\", "\"hi\"", "x\r\n"}) {
    std::vector<char> v(s.begin(), s.end());
    std::list<char> l(s.begin(), s.end());
    for (std::string spec : {"{:s}", "{:?s}", "{}", "{:n}", "{:>8s}", "{:s:}"}) {
      record(probe(spec, v));
      record(probe(spec, l));
    }
  }
  std::cout << '\n';
}
