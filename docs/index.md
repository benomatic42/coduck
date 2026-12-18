# CoDuck

CoDuck is a tool for working on software together with coding agents. It keeps the work there is to do, as products,
projects and issues, and the reviews of the branches that do it. You read, comment, edit and decide in a web page on
your own machine; your agents read and write the same things with the `coduck` command.

All of it is kept in one git repository of CoDuck's own, on your machine. There is no service to sign up for and no
account. A remote of that repository, when you set one, carries the same work to your other machines.

## Where to start

- [Concepts](concepts.md): the four kinds of things CoDuck keeps, what each one is and how they relate.
- [Managing work](managing-work.md): ways to use them, as a project, as an inbox to triage, or straight under a
  product, with the commands and what they print.
- [The CoDuck CLI, for agents and humans](cli.md): the `coduck` command, and the ways of working with agents it
  supports.

## The page, part by part

What the page of each kind of thing lets you do:

- [A product](product.md): its page, its origin, the labels it offers and its counts.
- [A project](project.md): the brief, the board in its two layouts and its order, and the reviews of the work.
- [An issue](issue.md): its text, its states and relations, the star, and the inbox where new issues are triaged.
- [A review](review.md): reading a branch's change, commenting, suggesting, editing and approving it.

And what works the same everywhere:

- [Writing](writing.md): Markdown, diagrams, the files you attach, and links to issues and to files.
- [Running code](running-code.md): blocks of SQL and Python that run from a review, on a version of DuckDB or a
  Python environment you choose.
- [Comments](comments.md): threads on reviews, issues and briefs, and what an agent sees of them.
- [Finding things](finding-things.md): the top bar, Home and its pins, the stars, the search, the lists and the way
  back.

For issues that are also on GitHub:

- [The GitHub sync](sync.md): keeping the issues of a product, the board of a project, or the Markdown files of a
  folder, equal to the issues of a repository or of a GitHub Project: a sync config, setting one up by questions,
  registering, listing, reading and retiring one, a sync run with its plan, its report and its log, what a sync run
  leaves for you to settle, a project sync, assignees and milestones, the watch that makes a sync run whenever
  something changed, and the comments of a mirrored thread.

For the machine CoDuck runs on:

- [Upgrading](upgrading.md): the line that upgrades CoDuck, what the upgrade does in order, what it refuses and how
  to go back.

For looking things up:

- [Issue File Header Specification](headers.md): the form of the header that opens an issue's file, the fields it
  holds with their schema, and the cases a reader of headers can be checked against.
- [Reference](reference.md): the exact description of every part of the page, every command, every format and
  every route.

To install CoDuck and open its page, follow the [Quickstart](../README.md#quickstart).
