# Writing

Every text in CoDuck is Markdown: the text of a product, a project and an issue, every comment and reply, and in a
review its description, its notes and the summary of Post all. They all take the same things: pictures and files you
attach, links to issues, links to files of a repository, and in a review diagrams and blocks of code that run. This
page shows what a text can hold and where each shows; the reference says exactly how each is read, in the sections
linked below.

## Markdown

A text is written in Markdown and shown rendered: headings, lists, tables, quotes, links and blocks of code,
coloured by their language. A list item that starts with `[ ]` or `[x]` shows a checkbox, which cannot be ticked.
Every editor has a preview beside it, or a tab Preview, so that you see the text as it will show before you save it.
Zoom, in the head of a text, lays it over the whole window, its editor too, until a second press or Escape, and
Preview, in the foot of an editor, hides the preview so that the Markdown takes the whole width. A wide table
scrolls sideways in its column.
An address written out becomes a link as on GitHub: one that starts with `http://`, `https://` or `ftp://`, one that
starts with `www.`, and an email address. A bare name with a dot stays text, as `MORNING.md` or `notes.py:42`, though
its ending is also a country's domain, and so does a bare domain, as `example.com`: write `https://` before it to
link it.

## Mermaid diagrams

A fenced block marked `mermaid` is drawn as a diagram:

    ```mermaid
    flowchart LR
        typed["Words typed"] ==> fold["Fold: case and accents"]
        fold ==> compare{"Every word in the note?"}
    ```

The page draws it in a review's description, in a Markdown file's views Rendered and Split, and in a file opened read
only, with the comments that stand inside them. A click on a drawn diagram opens it large, where the wheel zooms, a drag
moves it and Fit shows it whole again. Elsewhere, in the conversation of a review, a note, a preview, and the texts of
products, projects and issues and their comments, a Mermaid block shows as its source. [Markdown
views](reference.md#markdown-views) has the rest.

## Pictures and files you attach

A picture, a log or any other file can be attached to the text of a product, a project, an issue or a review, and is
kept with it in CoDuck's repository. There are four ways to attach one:

- **Paste** a file, as a screenshot copied to the clipboard, into the box of a text.
- **Drop** files onto the box.
- **Attach**, the button at the foot of the box, opens the browser's file picker. The dialogs that make a new issue
  or project have none, since the thing has no name yet.
- **The command**, for an agent:

```sh
coduck -n scout issue attach 5 "Search before the fix.png"
```

```
![search-before-the-fix.png](/assets/issues/5-search-misses-notes-with-accents/search-before-the-fix.png)
```

The command prints the line that puts the file into a text, and the page puts that same line in at the caret, with
`![Uploading NAME…]()` standing in its place while the file uploads. The box's Save, Comment or Post waits until every
upload in it has answered. The verbs `coduck review attach`, `coduck project attach` and `coduck product attach` do
the same for a review, a project and a product.

A picture, `.png`, `.jpg`, `.jpeg`, `.gif` or `.webp`, shows in the text, as wide as the text at most, and a click
opens it whole. Every other file, an SVG among them, is a link that downloads it. A file holds at most 5 MB.

Nothing attached is ever deleted. A file stays in the history of CoDuck's repository, of its remote and of every
backup for good, also once its link is taken out of the text. So attach no secret and no large data.
[Attaching a file](reference.md#attaching-a-file) in the reference has the rest, and its section Attached files the
names and the limit.

## Links to issues with `#`

Typing `#` in the box of a text opens a list of issues under the line you type on; the words after the `#` narrow
it, by the name and the title. The arrows move in the list, and Enter, Tab or a click puts the issue in as a link to
its page:

```markdown
The same folding is needed in [Search misses notes with accents](/issues/5-search-misses-notes-with-accents).
```

The link opens the issue's page wherever the text shows, in a new tab from a review, so that the review keeps what
you have not sent. Escape closes the list and keeps what you typed. A `#` after a letter or a digit opens nothing, so
`C#` stays as it is, and neither does `#` and a space at the start of a line, which starts a heading. A link to a
project or a product, `/projects/NAME` or `/products/NAME`, opens its page the same way.

A link to a thread of an issue or a project, or to one comment in it, takes the thread's address, as Copy link gives
it, root relative or in full: `[the question](/issues/NAME/thread/ID)` or `/issues/NAME/thread/ID/2`. It opens that
thread, and on the page of that issue or project it moves to the thread in place. A bare address in full shows as
"issue ID thread T".

## Links to files of a repository

A link to a file on github.com, as `https://github.com/OWNER/REPO/blob/REF/PATH`, opens in the page when a clone that a
review names on this machine knows that repository: a plain click shows the file from the clone in a new tab, read only,
and a link to the branch of an open review opens that review's file. Where no clone knows it, the link goes on to
github.com. A click with a modifier key, a middle click and Copy link give the address on github.com itself, for anyone
without your clones.

`coduck link`, run in a clone, prints such an address for a file of the current branch, or with `-a` of another
branch, a tag or a commit, as the remote holds it; `-o` names the remote:

```sh
coduck link -o github -a main README.md#searching
```

```
https://github.com/OWNER/lantern/blob/main/README.md#searching
```

Write such an address to point at a file of another repository, never a path of your machine, which nobody else can
follow. Within a review, a relative link to a file of the branch opens that file's card or the file read only, and
`owner/repo#12` links to number 12 of that repository on GitHub. [Links to files of other
repositories](reference.md#links-to-files-of-other-repositories) has the rest.

## Blocks of code that run

In a review, a block marked `sql run` or `python run` runs from the page when you press Run, and keeps what it
printed under it. [Running code](running-code.md) shows how.
