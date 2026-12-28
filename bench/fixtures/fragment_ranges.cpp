#include <iostream>
#include <ranges>
#include <string>
#include <string_view>
#include <fmt/ranges.h>

struct Word {
  std::string_view text;
  template <std::ranges::range T> Word(T&& t)
      : text(&*std::ranges::begin(t), std::ranges::distance(t)) {}
  auto begin() { return text.begin(); }
  auto end() { return text.end(); }
};

std::pair<std::string, std::string> observe(std::string line) {
  auto parts = line | std::views::split(',');
  auto words = parts | std::views::transform([](auto p) { return Word(p); });
  return {fmt::format("{}", parts), fmt::format("{}", words)};
}

int main(int argc, char** argv) {
  auto pair = observe("a,b-c,d-e,f");
  std::string want = "[['a'], ['b', '-', 'c'], ['d', '-', 'e'], ['f']]";
  if (std::string(argv[1]) == "probe") {
    std::cout << std::boolalpha << '[' << (pair.first == want) << ','
              << (pair.second == want) << ','
              << (fmt::format("{}", std::string("x")) == "x") << ']';
    return 0;
  }
  for (std::string s : {"only", "x,y", "123,45,6", "x y,a b", "ab,c,xy,z", "u,uu,u"}) {
    auto out = observe(s);
    std::cout << out.first << '|' << out.second << '\n';
  }
}
