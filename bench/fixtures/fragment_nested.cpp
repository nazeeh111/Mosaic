#include <iostream>
#include <string>
#include <vector>
#include <fmt/ranges.h>

int main(int argc, char** argv) {
  std::vector<std::vector<char>> items{{'a', 'b'}, {'c', 'd'}};
  if (std::string(argv[1]) == "probe") {
    std::cout << std::boolalpha << '['
              << (fmt::format("{}", items) == "[['a', 'b'], ['c', 'd']]") << ','
              << (fmt::format("{:n:n}", items) == "'a', 'b', 'c', 'd'") << ','
              << (fmt::format("{:n:n:}", items) == "a, b, c, d") << ']';
    return 0;
  }
  for (std::string s : {"", "z", "a'b", "123", "x\t", "\\", "test"}) {
    items = {std::vector<char>(s.begin(), s.end()), {}, {'q'}};
    for (std::string spec : {"{}", "{:n}", "{:n:n}", "{:n:n:}", "{::n}"})
      std::cout << fmt::format(fmt::runtime(spec), items) << "|";
  }
}
