<?php
declare(strict_types=1);

// No Composer plugins or project build scripts. Load the pinned package
// from source and use the supplied version for just the editable class.
error_reporting(E_ALL & ~E_DEPRECATED);
date_default_timezone_set('UTC');

use Carbon\Carbon;
use Carbon\CarbonInterval;
use PhpCsFixer\Fixer\Whitespace\StatementIndentationFixer;
use PhpCsFixer\Tokenizer\Tokens;

function loader(string $root, string $key, string $candidate): void {
    $repo = $root . '/' . $key;
    $autoload = json_decode(file_get_contents($root . '/php-input.json'), true, 512, JSON_THROW_ON_ERROR);
    $packages = [$repo];
    if (isset($autoload['tasks'][$key]['file'])) {
        $phar = $root . '/' . $autoload['tasks'][$key]['file'];
        require 'phar://' . $phar . '/vendor/autoload.php';
        $target = StatementIndentationFixer::class;
    } else {
        foreach ($autoload['dependencies'] as $name => $_) {
            $packages[] = $root . '/' . str_replace('/', '_', $name);
        }
        $target = CarbonInterval::class;
    }
    $mappings = [];
    $functions = [];
    foreach ($packages as $package) {
        $config = json_decode(file_get_contents($package . '/composer.json'), true, 512, JSON_THROW_ON_ERROR);
        foreach ($config['autoload']['psr-4'] ?? [] as $ns => $dir) {
            $mappings[$ns] = $package . '/' . $dir;
        }
        if ($package !== $repo) {
            foreach ($config['autoload']['files'] ?? [] as $file) {
                $functions[] = $package . '/' . $file;
            }
        }
    }
    spl_autoload_register(static function ($name) use ($mappings, $target, $candidate): void {
        if ($name === $target) {
            require_once $candidate;
            return;
        }
        foreach ($mappings as $ns => $dir) {
            if (str_starts_with($name, $ns)) {
                $path = $dir . str_replace('\\', '/', substr($name, strlen($ns))) . '.php';
                if (is_file($path)) {
                    require_once $path;
                    return;
                }
            }
        }
    }, true, true);
    foreach ($functions as $file) {
        require_once $file;
    }
    try {
        require_once $candidate;
    } catch (ParseError $e) {
        exit(7);
    }
    if ((new ReflectionClass($target))->getFileName() !== realpath($candidate)) {
        throw new RuntimeException('Wrong candidate loaded');
    }
    $required = $target === CarbonInterval::class
        ? [Carbon::class] : [Tokens::class, PhpCsFixer\AbstractFixer::class];
    foreach ($required as $class) {
        if (!str_starts_with((new ReflectionClass($class))->getFileName(), $repo . '/src/')) {
            throw new RuntimeException('The project source must take precedence');
        }
    }
}

function interval(string $start, int $days, int $minutes, string $zone, bool $absolute): array {
    $a = new Carbon($start, $zone);
    $b = $a->copy()->addDays($days)->addMinutes($minutes);
    $value = $a->diffAsCarbonInterval($b, $absolute);
    $first = unserialize(serialize($value));
    $second = unserialize(serialize($first));
    $observe = static function (CarbonInterval $v): array {
        return [$v->format('%r%y-%m-%d %h:%i:%s'), $v->invert, $v->days];
    };
    return [$observe($value), $observe($first), $observe($second)];
}

function carbonCases(bool $probe): Generator {
    if ($probe) {
        foreach ([[0, 0], [1, 0], [-3, -2], [12, 1]] as [$days, $minutes]) {
            yield static function () use ($days, $minutes) {
                [$before, $after, $again] = interval('2024-01-15 12:00', $days, $minutes, 'UTC', false);
                return $before[0] === $after[0] && $after[0] === $again[0];
            };
        }
        yield static fn () => unserialize(serialize(new CarbonInterval(3)))->y === 3;
        return;
    }
    foreach (['2020-02-28 17:00', '2023-12-30 00:20', '2024-03-30 20:00'] as $start) {
        foreach (['UTC', 'Europe/Berlin'] as $zone) {
            foreach ([-410, -1, 0, 2, 66] as $days) {
                foreach ([true, false] as $absolute) {
                    yield static fn () => interval($start, $days, 157, $zone, $absolute);
                }
            }
        }
    }
}

function fixCode(string $body): string {
    $prefix = "<?php\n";
    Tokens::clearCache();
    $tokens = Tokens::fromCode($prefix . $body . "\n");
    $fixer = new StatementIndentationFixer();
    $fixer->configure([]);
    $fixer->fix(new SplFileInfo('project.php'), $tokens);
    return $tokens->generateCode();
}

function formattingCases(bool $probe, bool $constants): Generator {
    if ($probe) {
        $correct = $constants ? [
            "class Demo\n{\n    protected const\n        ONE = 1,\n        TWO = 2;\n}",
            "class NextValue\n{\n    public const\n        A = 'a',\n        B = 'b',\n        C = 'c';\n}",
            "class Earlier\n{\n    const CODE = 1;\n}",
        ] : [
            'while ($again)' . "\n" . '    if ($done)' . "\n        break;",
            'if ($enabled)' . "\n    echo 1;",
            'for ($n = 0; $n < 4; $n++)' . "\n" . '    if ($n)' . "\n        echo 2;",
        ];
        $correct[] = "if (true) {\n    echo 1;\n}";
        foreach ($correct as $snippet) {
            yield static fn () => fixCode($snippet) === "<?php\n" . $snippet . "\n";
        }
        yield static fn () => fixCode("if (true) {\necho 4;\n}") === "<?php\nif (true) {\n    echo 4;\n}\n";
        return;
    }
    if ($constants) {
        foreach (['private ', 'protected ', 'public ', ''] as $prefix) {
            foreach (["\n        ", ' '] as $gap) {
                foreach (["\n        ", "\n    ", ' '] as $sep) {
                    $body = "class Clock\n{\n    {$prefix}const{$gap}START = 3,{$sep}STOP = 4;\n}";
                    yield static fn () => fixCode($body);
                }
            }
        }
    }
    foreach (['while ($go)', 'foreach ($rows as $row)', 'if ($condition)'] as $head) {
        foreach (['if ($ok)', 'while ($x)'] as $inner) {
            foreach ([0, 4, 8] as $indent) {
                $body = $head . "\n    " . $inner . "\n" . str_repeat(" ", $indent) . "echo 42;\necho 2;";
                yield static fn () => fixCode($body);
            }
        }
    }
    foreach ([0, 2, 4, 8] as $indent) {
        $body = "if (true) {\n" . str_repeat(" ", $indent) . "echo 7;\n}";
        yield static fn () => fixCode($body);
    }
}

[, $root, $key, $path, $stage] = $argv;
loader($root, $key, $path);
$probe = $stage === 'probe';
$tasks = str_ends_with($key, '-3005') ? carbonCases($probe)
    : formattingCases($probe, str_ends_with($key, '-7875'));
$rows = [];
foreach ($tasks as $call) {
    try {
        $rows[] = $call();
    } catch (Throwable $e) {
        $rows[] = $probe ? false : ['error' => get_class($e)];
    }
}
echo json_encode($rows, JSON_THROW_ON_ERROR), "\n";
