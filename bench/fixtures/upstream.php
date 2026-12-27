<?php
declare(strict_types=1);

namespace PhpCsFixer\Tests\Test {
    // The pinned test class supplies data vectors only. It never executes
    // inherited PHPUnit methods in this harness.
    abstract class AbstractFixerTestCase {}
}

namespace {
    use Carbon\Carbon;
    use Carbon\CarbonInterval;
    use PhpCsFixer\Fixer\Whitespace\StatementIndentationFixer;
    use PhpCsFixer\Tests\Fixer\Whitespace\StatementIndentationFixerTest as Provider;
    use PhpCsFixer\Tokenizer\Tokens;
    use PhpCsFixer\WhitespacesFixerConfig;

    require __DIR__ . '/support.php';

    function formatting(string $code, array $settings, bool $tabs): string {
        Tokens::clearCache();
        $tokens = Tokens::fromCode($code);
        $fixer = new StatementIndentationFixer();
        $fixer->configure($settings);
        if ($tabs) {
            $fixer->setWhitespacesConfig(new WhitespacesFixerConfig("\t"));
        }
        $fixer->fix(new SplFileInfo('project.php'), $tokens);
        return $tokens->generateCode();
    }

    function vectors(): array {
        require __DIR__ . '/provider.php';
        $rows = [];
        foreach ([
            'Fix' => Provider::provideFixCases(),
            'Fix with tabs' => Provider::provideFixWithTabsCases(),
            'Fix php 80' => Provider::provideFixPhp80Cases(),
            'Fix php 81' => Provider::provideFixPhp81Cases(),
        ] as $method => $cases) {
            foreach ($cases as $name => $args) {
                $label = 'Statement Indentation Fixer > ' . $method . ' with data set "' . $name . '"';
                if (isset($rows[$label])) {
                    throw new RuntimeException('Duplicate label');
                }
                $expected = $args[0];
                $input = $args[1] ?? $expected;
                $settings = $args[2] ?? [];
                $tabs = $method === 'Fix with tabs';
                try {
                    $rows[$label] = formatting($input, $settings, $tabs) === $expected
                        && formatting($expected, $settings, $tabs) === $expected;
                } catch (Throwable $e) {
                    $rows[$label] = false;
                }
            }
        }
        return $rows;
    }

    function translated(): array {
        // Mirror the behavior exercised by ConstructTest::testFromSerialization
        // at a deterministic midday. PHP object equality is a separate observation.
        Carbon::setTestNow(new Carbon('2024-01-15 12:00:00', 'UTC'));
        $rows = [];
        foreach (['en', 'ja'] as $locale) {
            $key = $locale === 'en' ? 'english' : 'japanese';
            $step = 'calculate';
            try {
                $today = new Carbon('today');
                if ($locale === 'ja') {
                    $today->locale($locale);
                }
                $v = $today->diffAsCarbonInterval(new Carbon('-3 days'));
                $step = 'round trip';
                $copy = unserialize(serialize($v));
                $rows["$key class"] = $copy instanceof CarbonInterval;
                $step = 'phrases';
                foreach (['before' => $v, 'after' => $copy] as $phase => $obj) {
                    $rows["$key $phase text"] = $locale === 'en'
                        ? $obj->forHumans(parts: 1) === '2 days'
                        : $obj->forHumans(['altNumbers' => true, 'parts' => 1]) === '二日';
                    $langs = array_keys($obj->getLocalTranslator()->getMessages());
                    $rows["$key $phase messages"] = $langs === [$locale] || ($locale === 'en' && !$langs);
                }
                if ($locale === 'en') {
                    $rows["$key locale"] = $copy->locale === $v->locale;
                    $copy->setLocalTranslator($v->getLocalTranslator());
                }
                $step = 'equality';
                $rows["$key equality"] = $v == $copy;
            } catch (Throwable $e) {
                $rows["$key $step " . get_class($e)] = false;
            }
        }
        Carbon::setTestNow();
        return $rows;
    }

    [, $root, $key, $file] = $argv;
    loader($root, $key, $file);
    $outcomes = str_ends_with($key, '-3005') ? translated() : vectors();
    echo json_encode($outcomes, JSON_THROW_ON_ERROR), "\n";
}
