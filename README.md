# untranslated

Make your first open-source contribution in your own language: **[cokeroach.github.io/untranslated](https://cokeroach.github.io/untranslated/)**

[![The site: 74 languages, each with the number of projects that are almost translated](https://raw.githubusercontent.com/CokeRoach/untranslated/main/docs/share.png)](https://cokeroach.github.io/untranslated/)

You don't need to write code. Pick one of 74 languages, and the site lists popular projects on GitHub that are not fully translated into it: almost done, more to do, or not started. Every project shows the strings that are left, and links to its translation files, its guide for contributors and the open pull requests in your language. It also says when a project translates on Weblate, Crowdin or a similar site. The numbers are counted again twice a day, and new projects are added every Monday.

## Check one project

You need Git and Python 3.11 or later.

```
pip install git+https://github.com/CokeRoach/untranslated
```

```
$ untranslated lissy93/dashy ko
lissy93/dashy: 506 strings in src/assets/locales
Korean: 302 missing, 0 still in English
  missing  general.close-modal
  missing  general.confirm
  ...
```

Leave out the language to see all of them. Only the translation files are downloaded.

## How strings are counted

A string is left to translate when the language's file doesn't have it, has it empty, or still has the English sentence. If nothing is missing and only one or two sentences are still in English, the project counts as done, because those are usually meant to stay. When a language has several files, such as `es`, `es-ES` and `es-MX`, the fullest one counts.

It reads JSON, YAML, TOML, gettext, Java properties, INI, Android, Apple (`.strings` and `.xcstrings`), Flutter, Fluent, XLIFF, .NET, Qt, and language files written as plain JavaScript, TypeScript or PHP.

What it gets wrong:

- **Other places.** Translations kept in another repository, or only on a translation site, are not seen.
- **English on purpose.** A project may want some sentences to stay in English.
- **Rules.** The notes about a CLA, sign-off or AI only say that the project's guide mentions them. Read the guide.

## Add or remove a project

Projects with at least 1,000 stars are found by topic. If one is missing or should not be there, [open an issue](https://github.com/CokeRoach/untranslated/issues/new/choose), or add it to [projects.txt](projects.txt) or [skip.txt](skip.txt).

## Translate the site

The site's own words are in [docs/ui](docs/ui). Copy `en.json` to your language's code, translate it, and add the code to the `UI` list in [docs/page.js](docs/page.js) and a button to `id="lang"` in [docs/index.html](docs/index.html).

## Development

```
pip install -e . pytest
python -m pytest
python -m untranslated.scan --out sample.json --strings docs/strings --limit 50
python -m http.server --directory docs
```

## License

MIT. The site is built on the design kit of [taste-skill](https://github.com/Leonxlnx/taste-skill), also [MIT](docs/assets/LICENSE), in [docs/assets](docs/assets).
