# Issue File Header Specification

An issue file is Markdown, with a header, also called front matter, prepended. Any text file that includes a header
that complies with this specification can be synced by the GitHub sync, which keeps issues in a folder of Markdown
files, or in CoDuck, equal to issues on GitHub. The headers of the files of CoDuck's own state repository, of its
products, projects and issues, have this form too.

The specification has two parts: the form of a header, and the fields that the header of an issue file holds. The
form is the one that CoDuck reads its own files with, in the command with `tasks.parse_header`
(`src/coduck/tasks.py`) and in the page with `parseHeader` (`src/coduck/page/core.js`). This is version 1.

## The file

- A file is text in UTF-8, without a NUL byte.
- Its lines end in a line feed alone. A file whose first line is three hyphens and a carriage return has Windows
  line endings, and that is an error. A carriage return anywhere else is no line end: it is a character of the
  value it stands in.
- Only the space and the tab are blanks. No other character is dropped anywhere.

## Where the header is

- A file has a header when its first line is exactly three hyphens, and a later line is exactly three hyphens. The
  header is the lines between the first line and the first such later line. That later line may be the last line of
  the file, with or without a line end.
- A first line of three hyphens with no later one is a header that is never closed, and that is an error.
- A file whose first line is anything else has no header. That holds for three hyphens followed by a blank, and for
  a byte order mark before the hyphens.
- A header can be empty: two lines of three hyphens with nothing between.

## The lines of a header

Every line between the two is a field, or an item of the field above it.

```text
field      = key ":" [ " " rest ]
key        = letter *( letter / digit / "-" )
item line  = "  - " item
```

- **A key** is a letter of A to Z or a to z, followed by any number of those letters, digits and hyphens.
- **After the key** comes a colon, and then either nothing or exactly one space and the rest of the line. Blanks at
  both ends of that rest are dropped.
- **A field with one value.** The rest is not empty and does not start with `[`. The value is the rest.
- **A field with a list in brackets.** The rest starts with `[`, and must end with `]`. What stands between is split
  at every comma, and blanks at both ends of each item are dropped. Nothing, or blanks alone, between the brackets
  is an empty list. An item can be empty, as between two commas or after a last comma.
- **A field with a list on lines.** The rest is empty. The items are the item lines that follow at once, none or
  more. An item line is exactly two spaces, a hyphen, one space and the item, and the item is not empty and does not
  start with a blank. Blanks at the end of an item are dropped.
- **Quotes.** A value or an item that is at least two characters long and has the same quote character at both
  ends, `"` or `'`, loses that pair. A pair of quotes with nothing between is an empty value. Any other quote stays
  as it is. A quote has no other meaning: nothing inside quotes is escaped, and a comma between quotes still splits
  a list in brackets. So an item that holds a comma needs a list on lines.
- **Every value and every item is text.** `13`, `yes` and `2026-12-16` are the texts they are written as.
- **A key stands once.** The order of the fields has no meaning. A list with no items and a field that is not there
  mean the same.

## What is an error

A header with an error is not read at all: a reader takes no field from it. These are all the errors, each with
what CoDuck calls it.

Of the file as a whole:

- The file holds a NUL byte, or is not UTF-8: a file that is no text.
- The first line is three hyphens and a carriage return: Windows line endings.
- No later line is exactly three hyphens: a header that is never closed.

Of a line of the header that is no field and no item of a list on lines, by the first of these that fits it:

- An empty line, or one of blanks alone: an empty line inside the header.
- A line whose first character after any blanks is `#`: a comment, which the header does not take.
- A line that starts with a blank and is no item line of a list on lines: an indented line that is no list item.
- Any other line that is no field, as one without the space after the colon, with a tab there, or with a key that
  holds an underscore: not a field in the form key: value.

Of a field:

- A key that stands twice: the field KEY appears twice, with the key in the place of KEY, said of each line with
  that key after the first.
- A list in brackets without its closing `]`: a list that opens with [ and never closes.

## The fields

The header of an issue file is read into fields by the rules above, each field one text or a list of texts. This
JSON Schema says which fields it must and may hold. CoDuck ships it in its package, as
`stored/issuefile/1/header.schema.json`.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "The header of an issue in a file, format 1",
  "description": "What the header of a Markdown file must hold for the sync to take the file as an issue. The header is read into fields first; a field holds one text or a list of texts.",
  "type": "object",
  "required": [ "state" ],
  "properties": {
    "state": {
      "description": "The state of the issue: a word of the built-in table, or a local value of a row under sync.value_mappings.state of the sync config. The sync checks the word itself.",
      "type": "string",
      "minLength": 1
    },
    "labels": {
      "description": "The labels of the issue.",
      "type": "array",
      "items": { "type": "string", "minLength": 1 },
      "uniqueItems": true
    },
    "assignees": {
      "description": "The people the issue is assigned to, as texts.",
      "type": "array",
      "items": { "type": "string", "minLength": 1 },
      "uniqueItems": true
    },
    "milestone": {
      "description": "The milestone of the issue.",
      "type": "string",
      "minLength": 1
    },
    "twin": {
      "description": "The issue on GitHub that this file is paired with, as OWNER/NAME#NUMBER. The sync writes it.",
      "type": "string",
      "pattern": "^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+#[1-9][0-9]*$"
    }
  },
  "additionalProperties": {
    "description": "Any other field. The sync keeps it as written and never reads it.",
    "anyOf": [
      { "type": "string" },
      {
        "type": "array",
        "items": { "type": "string" }
      }
    ]
  }
}
```

To check a header against the schema, give it the fields as one object: a field with one value as a string, and a
list as an array of strings. A file without a header has no fields, and neither has one whose header has an error.

A field that takes one value, `state`, `milestone` or `twin`, may also be written as a list of one item on its own
line, and an empty value counts as none, in quotes too, as a field with nothing does. Give the schema such a field as
it reads: the item as a string, and no field at all for one with no value, so that `state:` above one item line
`- todo` is the state `todo`, and `twin: ""` is no twin and no error. A list of two items or more, or one in
brackets, where one value goes stays a list, which the schema refuses.

An issue of CoDuck's own state repository needs `product` as well, and may hold more fields, which the reference
lists under [The format, version 1](reference.md#the-format-version-1). To this schema they are other fields.

## How CoDuck writes a header

A writer may write any header that reads as above. CoDuck itself writes in one way, and the GitHub sync writes a
file in the same way:

- a value as `key: value`, and a list one item per line, so that a change of a list shows as one line in a diff. A
  list that became empty is left out with its key;
- a value or an item in quotes only where reading it back would lose something: where it has a blank at an end,
  where it has the same quote character at both ends, or where the value of a field that takes one value starts
  with `[`. The quote is the one that does not stand at either end;
- a value or an item on one line. One that holds a line end cannot be written;
- every other byte of the file as it was.

## It is not YAML

Many headers read as YAML as well, and a git host then shows them as a table. A YAML reader differs where a header
holds a number, a word as `yes`, a date, an item that starts with `*`, or quotes with an escape, and a YAML writer
can write a header that this form does not take, as items at the start of a line or a long value on two lines.

## The cases

CoDuck holds both of its readers, the one of the command and the one of the page, to one table of cases. Those cases
are the test of this specification as well. So that another program can be checked against them, they ship with the
specification as a file of data, `stored/issuefile/1/cases.json` of the package, beside the schema: in CoDuck's
repository the folder is `src/coduck/stored/issuefile/1/`.

The file is one JSON object with `format`, the number 1, `cases` and `files`.

- Each of `cases` has a `name`, which says what the case shows, a `text`, the text of a file, and a `header`, what
  a reader must give of that text:
  - `present`: whether the file has a header, closed by its later line of three hyphens;
  - `unclosed`: whether its header is never closed;
  - `crlf`: whether it has Windows line endings;
  - `ok`: whether the file has a header without an error;
  - `fields`: the fields in the order of their lines, each with its `key`, its `line`, counted from 1 in the file,
    and either its `value`, for a field with one value, or its `items`, for a list;
  - `problems`: the errors of the lines of the header in the order of the lines, each as a line, counted from 1,
    and what CoDuck calls the error.
- Each of `files` is a file that is no text, whose bytes a JSON text cannot hold as they are: its `name`, its bytes
  as `base64`, and `why` it is no text, `it holds a NUL byte` or `it is not UTF-8`.

A header with an error has `ok` false, and a reader takes no field from it. The `fields` of such a case are what
CoDuck's readers read of its lines before they refuse the header, given so that a reader built as they are can be
compared with them, and its `problems` are the errors a reader must find.

No file of CoDuck's source holds two hyphens in a row, so in the text of this file every second hyphen of a run is
written as its JSON escape, `\u002d`. A JSON reader gives the hyphens back.
