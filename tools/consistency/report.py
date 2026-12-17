"""How a finding is written down."""


class Issue:
    def __init__(self, level, where, message):
        self.level = level
        self.where = where
        self.message = message

    def __str__(self):
        return "%-5s %s: %s" % (self.level, self.where, self.message)


def split(issues):
    errors = [i for i in issues if i.level == "ERROR"]
    warnings = [i for i in issues if i.level == "WARN"]
    confirmed = [i for i in issues if i.level == "OK"]
    return errors, warnings, confirmed


def print_report(issues, quiet=False):
    errors, warnings, confirmed = split(issues)
    print("captchaocr consistency check")
    print("  facts:     facts.json")
    print("  inventory: dataset/dataset_inventory.json")
    print("  checked:   README.md, README.ru.md, docs/*.md, docs/index.html, docs/demo/, CITATION.cff")
    print("")
    if not quiet:
        for issue in errors:
            print(issue)
        for issue in warnings:
            print(issue)
        if not errors and not warnings:
            for issue in confirmed:
                print(issue)
    print("")
    print("%d fact(s) confirmed, %d error(s), %d warning(s)"
          % (len(confirmed), len(errors), len(warnings)))
    return errors, warnings
