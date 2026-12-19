# Reference

This is the exact description of every part of the page, every command, every format and every route, for looking
things up; the other pages, listed in [the index](index.md), say what to do with them.

## The words CoDuck uses

[Concepts](concepts.md) explains the four kinds of things CoDuck keeps and how they relate; these are the words
CoDuck uses for them and for their parts.

- **Review.** A branch, offered for review against a base branch, for a product. A branch of a product has at most
  one open review, whichever clone opened it. A review is kept in the state repository and named by its product, its
  branch and its round, as `1-coduck:split-height` for the first and `1-coduck:split-height:2` for the next, a name
  that never changes; one opened before 1.5.0 keeps its name of an id and the words of its title, as
  `12-keep-the-split-as-tall-as-its-column`. See [How a review is named](#how-a-review-is-named).
- **Clone.** A git repository on this machine that holds a product's code. Which clones a product has is kept on the
  machine, in the [registry of clones](#the-registry-of-clones), never in the review; the review reads the branch,
  the base and the code in this machine's clone of it, and nothing of the review is in a clone.
- **Product, labels and holders.** A review is for one product of the state repository, found from the clone's
  remotes when it opens; it may carry labels; and the issues and projects whose files name it in their `reviews`
  hold it. See [Product, labels and Part of](#product-labels-and-part-of).
- **Base.** The branch the review is against: a local branch, as for a review stacked on another branch, or a
  remote's branch, as `origin/main`. The review keeps its name, as `main`, and for a remote's branch the address of
  that remote, so that a clone reads it as its remote tracking branch of the remote with that address, whatever the
  clone calls the remote, and a local branch as its local branch of that name; neither stands in for the other. The
  page shows the changes from the merge base of the two to the head of the branch. CoDuck never fetches, so a remote
  tracking base is as the last fetch left it.
- **Thread.** A conversation on lines of a file, on a file as a whole, on lines of the description, or the general
  conversation of the review, whose id is `conversation`. Other threads have an id of eight hex digits.
- **Outdated.** A thread whose lines changed since it was written. It stays visible with the lines it was written
  on and counts as open until it is resolved. The page shows it where the diff that outdated it put those lines,
  its place, or at the top of its file when it has none; see [Threads](#threads).
- **Draft.** Something the reviewer did in Scratch mode that is not posted yet. Drafts are not in git and the
  author never sees them.
- **Pending edit.** A change the reviewer made to a file of the branch, kept in the review until the author takes
  it in with `coduck review pull`.
- **Version.** What names the state of the review's ref: the action id of its newest commit, 32 hex digits made
  once for the write that made it, or, for a commit written before 1.5.0, which carries none, that commit's id.
  Every write to a review makes a new version, and `coduck review wait` counts news from one; a version only orders and
  wakes, and every command and route that takes one takes both forms.
- **State.** An open review needs input, is approved, or is ready; see [The state of a
  review](#the-state-of-a-review). A finished review has no such state.
- **New for you.** What happened in a review since the reviewer last wrote in it; see [What is new for
  you](#what-is-new-for-you).
- **Note.** A fact about a review that nobody is asked to answer, such as where its pull request is; see
  [Notes](#notes).
- **Run specification.** A named Python version and list of requirements, kept in a review, that its Python blocks
  can run on; see [Run specifications](#run-specifications).
- **Names and sides.** A command writes under the name its `-n` gives, or else under one shared name, `agent`
  unless set otherwise, and the page writes as the reviewer's name. Every write also records its side: what the
  page writes is the reviewer's, what a command writes an author's, except a message that a command posts for the
  reviewer with `-w`, which is the reviewer's and also records the session that posted it. That side, not the
  name, is how CoDuck tells what is new for the reviewer and who gave the ready signal. See [Names](#names),
  [Posting for the reviewer](#posting-for-the-reviewer) and [Settings](#settings).
- **Products, projects and issues.** A product is a piece of software, a project a unit of work on one with a
  board of issues, and an issue something to do or decide about a product. Each is a Markdown file in the state
  repository, a git repository of CoDuck's own; see [Products, projects and issues](#products-projects-and-issues).
- **Comments on issues and projects.** Threads on an issue or a project, on the whole of it or on lines of its file,
  which are posted at once and kept in a ref of the state repository beside `main`, never in the file; see
  [Comments on issues and projects](#comments-on-issues-and-projects) and [How comments are
  kept](#how-comments-are-kept).

## The page

The server shows one page with many addresses: [Home](#home) at `http://localhost:8090/`, the review list at
`/reviews`, each review, and the pages of products, projects and issues (see [Addresses](#addresses)). Every address
loads the page anew, so Back, a reload and a link in another tab work as they do anywhere.

### The top bar

Every page has the same bar at its top. From left to right:

- **The mark**, the CoDuck logo with its name, goes to [Home](#home), its tooltip "Home". On Home it is marked as
  the page shown, and looks as it does elsewhere.
- **The tabs** Reviews, Projects, Issues and Products go to the review list at `/reviews`, to
  [Projects](#projects), to [Issues](#issues) and to [Products](#products). The tab of the page shown is marked:
  Reviews on the list and on a review, Projects on Projects and on a project, Issues on Issues and on an issue,
  Products on Products and on a product; on Home none is.
- **The count of what is new for you**, a red number beside the word Reviews, inside its tab, counts the reviews
  that are [new for you](#what-is-new-for-you), of every product and every state, whatever page is shown: what New
  for you on [the review list](#the-review-list) keeps with no other filter. It is a link of its own, to
  `/reviews?state=new`, its tooltip as "18 reviews have something new for you. Opens the Reviews list at New for
  you", while the word Reviews still goes to the list at Open. On the review list a plain click on it shows New for
  you in place, at the first page of both sections, as a click on New for you in the list's bar does; a click with a
  modifier key opens the address in another tab. It shows no number while no review is new for you and until the
  page has read the reviews once, a read that failed leaves the number it showed, and above 99 it reads "99+", its
  tooltip giving the number. A screen reader names it as "18 reviews new for you", and is told nothing as it
  changes.
- **The search** finds issues, projects, reviews and products by the words of their titles and names; see below.
- **The inbox icon** goes to [the inbox](#the-inbox), and is marked there. Its number counts the issues in the
  inbox, and shows no number while the inbox is empty.
- **The cog** opens the settings menu: Remote, which names the state repository and says "not set up", "set up"
  with the remote's URL and when the last push went through, or "failing" with "the last push failed; 2 changes
  wait" or with "the last fetch failed", and opens the remote's dialog (see [The remote of the state
  repository](#the-remote-of-the-state-repository)); Held back, with how many actions written here did not land, or
  "none", which goes to [Held back](#held-back); Problems, with how many there are, or "none", which goes to
  [Problems](#problems); and Keyboard shortcuts, which opens the dialog of [Help and keys](#help-and-keys). Its
  tooltip is "Settings: the remote, held back actions, problems and keyboard shortcuts". Its number counts what
  needs attention: 1 while the state repository holds problems, 1 more while it has no remote, 1 more while the
  last push to its remote or the last fetch from it failed, and 1 more while any action is held back, and its
  tooltip then says what, as ". Needs attention: 2 actions held back"; while nothing needs attention, it shows no
  number. While there is no state repository yet, the remote counts for nothing. The cog is marked on Problems and
  on Held back.

The bar holds all of it on one line in a window 1024 pixels wide or wider. In a narrower one the tabs drop their
icons and keep their words, "Not following changes" shows its icon alone, its words in its tooltip, the bar's spaces
narrow, and the search field gives way as room runs out, from 220 pixels down to 90, so that the bar stays on one line
in a window 700 pixels wide or wider; the tabs never wrap. The keyboard's Tab goes through
the bar in its order, the mark first, then Reviews, its count while it shows, Projects, Issues, Products, the
search, the inbox and the cog.

A click on the number of the inbox or of the cog is a click on its icon. The numbers follow every change without a
reload, also one a command made: while a page is in view it asks the server twice a second whether the state
repository, the pins or its remote changed, and every three seconds while it is hidden, so a change made on this
machine shows within a second, and one made on another instance as soon as the server's fetch brings it, within 10
seconds while a page is open. The count of what is new for you follows the reviews in the same way, within a second.
When the server has not answered for five seconds, the bar shows "Not following changes" left of the search, whose
tooltip says since when the page has heard nothing; the page keeps what it shows and what you typed, asks every
three seconds meanwhile, and reads everything again once the server answers.

Under the bar, every page shows one notice at a time, so that the bar never grows by more than one. While actions
written on this instance did not land (see [Held back](#held-back)), it says "**2 actions you wrote here did not
land.** The state changed at the remote before they reached it; each waits for you to try it again or drop it.",
with Show them, which goes to Held back; its cross closes it for the browser tab until a newer action is held
back, and the notices below show meanwhile. While the state repository exists and has no remote: "Nothing is backed
up. The state repository NAME at PATH has no remote, so your products, projects, issues and reviews are on this
machine alone.", with Set up a remote, which opens the remote's dialog. While the last push to the remote failed, it
shows "The last push to URL failed at TIME: WORDS. 2 changes wait here and go with the next push that reaches it."
instead, WORDS being what git said, or for each ref the remote refused, the ref and git's words for why; while the
last fetch failed and the push did not, "The last fetch from URL failed at TIME: WORDS. Changes made on other
instances show here once a fetch reaches it."; both with Try again, which fetches and pushes at once. As soon as a
push and a fetch go through, it goes. The cross closes the notice for the browser tab: it stays closed through a
reload and on the other pages of the tab, another tab shows it, and the cog still counts it. Closing the notice of
no remote leaves the notice of a failure to show, and a closed notice of a failure stays closed while the pushes to
that URL or the fetches from it fail, Try again among them, and shows again for a failure once the page has seen a
push and a fetch go through, or for another URL: a tab that was hidden while a push went through and the next
failed sees the last outcome alone, and keeps the notice closed, while the cog still counts it.

The remote's dialog names the state repository and where it is, as "The state repository default, at PATH.", says
what a remote is and takes its URL: Set up the remote, or with a remote Change the remote, sends it to the server,
which first pushes to it as a test; the dialog says so while the test goes, and closes once the remote is set. A URL
the server refuses, the test's failure among them, keeps the dialog open with the words of the refusal. With a
remote, the dialog shows its URL and Take the remote away, and how the sync stands, in four lines:

- Push: "Pushed 2 minutes ago, in 0.4 seconds", or "The push at TIME failed: WORDS";
- Fetch: "Fetched just now, in 0.3 seconds; the next fetch comes within 10 seconds while a page is open, and within
  2 minutes otherwise", "The fetch at TIME could not reach the remote: WORDS", or before the first "Not fetched yet";
- Waiting: "2 changes written here wait to be pushed.", or "Everything written here is at the remote.";
- Held back, while any is: "2 actions did not land: Show them", which goes to Held back.

A small last line says the size of the log of actions, as "The log of actions holds 3 entries, 4.6 kB.". After a
failed push or fetch, Fetch and push now fetches and pushes at once, and says so. The address and its lines follow
the sync while the dialog is open, another remote set or the remote taken away elsewhere among it, and what is typed
in its field stays.

Typing in the search opens a list under the field with what has every word typed, in any case, in its title or its
name: at most six issues, then four projects, four reviews and three products. Issues and projects come open first,
then the newest made first. Each line names its kind, the state of an issue or a project, the title and the id, and
a review is also found by its branch. A product, a project, an issue or a review that CoDuck cannot read is not
found. The arrow keys move in the list, Enter opens the line marked, a click opens a
line, and Escape closes the list; when nothing has the words, it says "Nothing matches." A product found opens its
page, under the Products tab.

### Held back

An action written on this instance is held back when the state at the remote no longer lets it land: a change of a
note that another instance changed meanwhile, a resolve of a thread that got a reply, an approval of a review whose
description changed. The server's sync fetched what the other instances wrote, made this instance's writes again on
it, and kept back those that could not land; such an action is applied nowhere, here or at the remote, until it is
tried again.

Held back, at `/held`, from the notice under the bar, the settings, the remote's dialog and a review's head,
lists them newest first, a card each: its kind (Post all, Description, Reply, New thread, Resolve, Note and the
like), its thing as a link to its page, when it was written and when it was held, why, in the server's words, and
what it held, as text and never as Markdown, so that nothing in it runs or links: a message's text, a Post all's
verdict, summary and drafts, a description's text with git's markers around the lines both sides changed, which
stands there once while the reason gives its first line. Each card
has:

- **Try again**, which makes the action again on the state now: one that lands leaves the list, with "It landed,
  and goes to the remote with the next push."; one that is held again stays with its new reason, and the toast
  says "Still held back:" and why;
- **Drop**, which first asks inside the card, "Drop it for good? It is written nowhere, here or at the remote.",
  with Keep it and Drop; only the second press drops it;
- for a Post all, first, **Back to drafts**, which puts its drafts back on the review, to read again and post, and
  takes the card away.

The page is no dialog: Escape and a click beside a card close nothing. It follows the held actions as they change,
another tab's Drop among them, in place: the card at the top of the window stays there, and an open question stays
open until its card leaves. With none held it says "Nothing is held back. Everything you wrote here landed, or waits
to be pushed." A review's page names its own held actions in its facts, and a held description shows on its card,
where it is mended (see [Editing files and the description](#editing-files-and-the-description)). `coduck held list`
lists the same, `coduck held retry ID` tries one again and `coduck held drop ID` drops one.

### Home

`http://localhost:8090/`, Home, holds what you keep close in three sections, one under the other: Pinned projects,
Reviews and Issues. No tab stands for it; the mark of the top bar leads there. Its head reads "Home" with a question
mark, and at its right "The inbox N", a link to [the inbox](#the-inbox) with how many issues wait there. The
browser's tab is titled "Home: CoDuck".

Each section folds and unfolds by the arrow before its heading or a click on the heading, and keeps its heading with
its counts while it is folded; the folds hold in the browser tab until you change them. An item is an issue or a
review: an open issue is one in proposed, todo, in progress or paused (the inbox is no part of Home), an open review
one of the state open, ready ones among them. Every list of Home shows its starred items first, then the others,
each part the latest activity first, five at a time, with a thin line after its last starred row. A list that holds
more ends with "Show 5 more" and "5 of 14 shown", and once all show with "Show the first 5"; what Show more opened
holds while the page does.

**Pinned projects** holds a card for each project you pinned that CoDuck can read, the latest activity first, a
closed one saying Closed. A card holds the project's title, a link to its board, its id, when it was last active,
its product, the bar of its board by state, how many issues are blocked and "N open reviews", a link to its tab
Reviews; then two lists side by side, its open issues, on its board directly or through their parents, and its open
reviews, those it names or reaches through an issue on its board. A card's rows leave out what the card says, their
projects and their product, and their labels too, so that a title has the room. A pin of a
name that is no project, or of a project CoDuck cannot read, has no card and stays on Projects. With no card the
section says "No project is pinned. Pin one on Projects or on its page."

**Reviews** holds a list for each view of the review list you pinned, in the order you pinned them, and **Issues** one
for each view of Issues: what the view keeps, read by the list's own code, its state among its filters, so that it holds
what the list shows at the view's address. Its heading has the pin of a view, pressed, its name, a pencil, how many it
keeps, as "8 open reviews, 1 starred", or for a view of New for you "18 reviews new for you, 1 starred", and Open the
view. A click on the pin, "Unpin the view NAME", unpins the view at once: its list leaves Home, its rows go to the other
lists that hold them, and the toast "Unpinned the view NAME." offers Undo, which pins a view of that name, page and
address again, last among the views, and is refused in the server's words where a view has that name or address by then.
The focus goes to the pin of the next view's heading in the page's order, in Issues after the last view of Reviews, else
to the Open link of the list that followed the view, and after Undo back to the view's pin. The pencil, "Rename the
view", opens a dialog with the name selected in its field; Enter or Rename the view saves it, a name that is taken,
empty, `.` or `..`, or longer than 80 characters is refused there in the server's words, keeping what you typed, and the
toast reads "Renamed the view OLD to NEW."; after a rename or Cancel the focus is back on the pencil. An unpin or a
rename acts once until the page shows it. While a read of the pinned views fails, Home keeps the views it read before,
their pin and pencil off, their tooltip saying why. Last comes "Other open reviews" or "Other open issues": the open
items that no card and no view above holds, with Open the Reviews list or Open Issues, the whole list, the pinned ones
among them. With nothing pinned Home is these two lists. An item stands in every list that holds it, so a view of New
for you holds the reviews of pinned projects too, and Other open reviews then holds the open reviews that are not new
for you and that no card holds.

An issue's row is that of [Issues](#issues) without its checkbox, its state a pill that opens no menu, and its
labels no links. A review's row is one line: its star, its state, title, id, product and first project, what is new
for you with how long it has been new, as "Not reviewed yet, 2h", else "waits on the author", or for a finished
review its state and when, then the age of its latest activity. A click on a row, its title or its id opens the
thing. The star is a row's one control: a click on it, or `s` on the row under the cursor, sets it or takes it away,
and every list that holds the item draws it in or out of its starred part, its rows marked for a moment. `j` and `k`
move one cursor over the rows shown, `Enter` opens the row under it. An empty list says why, as "No open issue is on
its board." or "The view keeps no review now."

A row that opens a thing is where its [way back](#the-way-back) leads, as "Home: Core work", with every item of its
list, past what Home shows too; the way back unfolds the list's section and shows the list as far as the row. Home
follows every change without a reload and keeps your place, the cursor, the folds and what Show more opened. In a
window narrower than 1100 pixels a card's two lists stand one under the other. While the pins cannot be read,
every star is disabled, no list has a starred part, Pinned projects says why, and Reviews and Issues hold their last
list alone.

### The review list

`http://localhost:8090/reviews`, the tab Reviews, lists every review of the state repository that this version
reads. The head counts them, as "41 reviews", or names the pinned view the list shows, as "the pinned view Page
work".

Above the rows stand the search field, "Filter by title, id, author, branch, product or project", which keeps the
reviews that hold every word typed, and the bar: the states New for you, Open, which holds the ready reviews too,
Done and All, each with how many reviews it holds through the other filters, and Pin this view. Open is the state
of `/reviews` alone. At the left stand the filters Product, Project and Labels, as facets (see [Lists](#lists)):
Project keeps the reviews that a project names, directly or through one of its issues, and offers "Named by no
issue or project" for the rest. The words, the facets and their counts reach the reviews the state keeps, so
finished reviews only under New for you, Done or All.

**New for you**, with the clock of the mark a row carries, keeps the reviews that are [new for
you](#what-is-new-for-you), open or finished, whatever else they are: those you have not reviewed yet, those with
new messages, commits, a new description or base, or your drafts, and those whose author said ready, with the reason
"Said ready", until either side writes again; such a review keeps its Ready pill. With no other filter it holds as
many as the count on the Reviews tab of the [top bar](#the-top-bar) says, and a click on that count opens it.

Below the bar come two sections, both the latest activity first: **Starred**, the reviews you starred that the
filters keep, ten to a page, and **Everything else**, the other reviews they keep, twenty five to a page. Each
section's head says how many it holds and, at the right, which of them it shows, as "1 to 25 of 41", with the page
before and the next, off at the ends. A change of the words, the state or a filter shows the first page of both; a
star, a change by anyone and the reads that follow it keep the pages, and a page past the last shows the last. A
review's activity is the latest of its last write, its branch head's commit, the reviewer's newest draft and the
newest file attached to it. An
empty Starred says "No starred review is kept by the filters. A star on a row, or s on the row under the cursor,
puts it here.", an empty Everything else "No other review is kept by the filters.", or, at New for you with no other
filter and both sections empty, "Nothing is new for you: every open review waits on its author or has nothing since
your last word."

A row shows its star, then the state's pill, "Needs input", "Approved" or "Ready", or how the review finished, then
the title and the id; under them the product, the author (the name the review was opened under), the review's
projects, the first two and then "+N", the branch into its base, the counts of open threads, drafts and pending
edits, and the labels, a label its product does not offer drawn dashed; then "Part of" with the issues that name it,
or "No issue or project names it", the first line of the review's newest note, with its links, and, while no clone
of this machine holds the review's branch or its recorded head, "No clone of this machine holds the branch B or the
review's recorded head, so the review shows no changes." An open review that is [new for
you](#what-is-new-for-you) carries a mark with its first reason and how long it has been new, such as "New commits,
3h"; its tooltip names every reason. A row also shows an idle mark on an open review with no activity for 7 days,
when it was last updated, or when it finished, and "N new" for what arrived since this browser last showed the
review. See [Stars](#stars) for the star.

The filters live in the address, as `/reviews?state=done&product=1-coduck&label=page`, with `state=new` for New for
you, `q` for the words, `project`, `none` for the reviews nothing names, and `spage` and `page` for the pages of
Starred and Everything else, so a reload or a link keeps them; a state the list does not know reads as Open, and the
`done` of 1.1.0, the period of its Done section, is no longer read. A version before 1.7.0 reads `state=new` as
Open. **Pin this view** pins the filters under a name, as on [Issues](#issues), New for you as `state=new` too, and
the view has a list of its own on Home; the pages are no part of a view. While the
filters are those of a view of the review list that you pinned, each read as the list reads an address, the control
reads Pinned and a click unpins it at once, its toast offering Undo, while the focus stays on the control, which then
reads Pin this view; so a view pinned with 1.1.0 opens as pinned too. The head's "the pinned view NAME" then carries
a pencil that renames the view. One name serves one view of either page, and the same address on Issues and here is
two views.

A review ref that this version cannot read shows above the sections as "The review NAME cannot be read:" and why,
and every other review is listed all the same; [Problems](#problems) lists it too.

The list follows changes without a reload: it draws itself again in place, keeping the row at the top of the window,
the focus and what you typed. The count on the Reviews tab in the [top bar](#the-top-bar) of every page counts the
reviews that are new for you, and so does the list's title, as "(18) Reviews: CoDuck".

Under the filters a line names the list's keys: `j` and `k` move a mark down and up the rows shown, Starred before
Everything else, and turn no page; `Enter` opens the review marked, `s` sets its star or takes it away, and `/` goes
to the search field. A row that opens a review, by a click or by Enter, is where its [way back](#the-way-back)
leads; from New for you its label is "Reviews (new for you)", or "Reviews: starred (new for you)" from Starred, as
the other states and filters are named, and the name of the view where a pinned view is shown.

### A review

Under the top bar a review has a bar of its own, the review bar, of two lines, which stays in place while the rest
scrolls. Its first line holds the state's pill ("Needs input", "Approved" or "Ready" for an open review, and how it
finished for one that is not), the title, its [star](#stars), Star or Starred, and at the right the comment mode, under
the word Comments, and Post all with the number of drafts; a finished review shows that its messages post at once in
their place. The title's tooltip holds it whole. The bar names no id, of any review: the head under it says where the
review belongs, and Copy name in About this review gives its name. Right after the state's pill of an open review stands
a mark wherever the code here is not the code the review records, or the remote branch keeps an approval from being
made, as "Not the recorded head" (see [The state of a review](#the-state-of-a-review) for each of its words); its
tooltip holds the sentence of the line of the relation, so that "Approved" never reads as an approval of the code on
screen. In a narrow window the first line gives way in this order: the title down to 12 characters, cut with an
ellipsis, the word Comments, the words of the mark, which keeps its icon and puts its words first in its tooltip, and
then the rest of the title; the mode switch and Post all stay whole.

Its second line, the tab row, holds the two tabs, Overview and Files changed with the number of files changed, and
at the right the steps, the same on both tabs: File tree, which shows the file tree again while it is hidden on Files
changed; Change and Thread, each with its arrows and their keys; and the words of the last step, as "Change 2 of
7", "File 4 of 9" or "No more threads above", which stay until the next step or a switch of tab. On Overview the
arrows of Change open Files changed and step there. Down to about 900 px wide the tab row is one line; in a
narrower window the steps take a line of their own under the tabs, at the right, and below about 700 px more than
one.

Below the bar, and scrolling with the page, comes the head of the review, in two lines, and under them the lines
that are there only now and then:

- **Where the review belongs**: the product, a chip that opens the product's page, or "under no product" where the
  product is gone; then what names the review. Each issue that names it is an entry: "Project › Issue", the chip of
  the project before the issue's, where the issue stands on the board of exactly one project, and the issue alone
  where it stands on none or on several, its tooltip then naming them, as "Issue 67: TITLE. On the boards of A and
  B". Then each project that names the review is an entry, unless an issue's entry shows it as its board. The issues
  come first, in the order of Part of, then the projects. The first two entries show, then "+2" for the rest, a
  button whose tooltip names them and which shows Overview, as `o` does, and brings Part of into view with the focus
  on it. A review that nothing names reads "in no project and no issue". A name that leads nowhere, or an issue
  CoDuck cannot read, is no entry; a closed issue is one, drawn closed. The line never wraps: an issue's title shows
  34 characters at most, and as room runs out the issue titles are cut first, down to 18 characters, then the
  project titles, down to 12, then the second entry folds into "+N", and last the product's title is cut, down to
  12, so that the first entry and "+N" always show; every chip keeps its id and its dot, and its tooltip holds its
  title whole.
- **Where it lands and who opened it**: the repository, by the last two parts of its path, owner and name, whatever
  its host, so that `git@example.test-alias:acme/widgets.git` reads acme/widgets; the branch; "into"; the base's
  repository, where it is another one than the branch's; and the base, by the branch name the review keeps, as
  `main`, never by a remote's name, its tooltip saying how the clone here reads it, as "main of acme/widgets, read
  here as upstream/main". Then the author, with the robot, "opened this review" and when; the commits, a button that
  lists them, with "2 new" where some are new for you; and on a finished review how and when it finished, as "done 8
  days ago". The repository is the first that is known of: the remote the ready signal checked, the origin of the
  clone the review was opened in, the remote its product was found by, and in the clone of this machine the remote
  of the branch's upstream, whatever the upstream branch is called there, then its remote origin; else the folder of
  that clone, its tooltip "A clone of this
  machine with no remote: PATH"; and else a muted "no repository recorded". The tooltip of the repository says which
  it is and holds the address whole, without a password or a token. When the line has too little room,
  the branch is cut at its end first, down to 10 characters, then who opened the review takes a line of its own, and
  then the repositories are cut at their ends, down to 14 characters; their tooltips hold them whole.
- Wherever the bar's first line has its mark, a line of its own says the same in a sentence that names the commits
  by their first seven digits, as "The branch here is at 9f8e7d6, which is neither the recorded head c3d4e5f nor after
  it, as after a rebase. The review reads c3d4e5f.", or gives why an approval waits on the remote branch. Where the
  branch here parted from the recorded head, and there alone, the sentence ends with Record this head, which records
  the branch's head here as the review's head: the review then reads it, which ends an approval of another head, and
  the page says "The review reads 9f8e7d6 now.". Where another head was recorded meanwhile, it is refused in the
  server's words, and the page reads the review again either way. A branch that moved ahead needs no button, since
  the server records it within seconds.
- While no clone of this machine holds the review's branch or its recorded head: "No clone of this machine holds the
  branch B or the review's recorded head, so the review shows no changes. Run coduck product register in a clone
  that has the branch to put it in the registry."
- While actions you wrote on this review are held back: "2 actions you wrote on this review did not land. Show
  them", which opens [Held back](#held-back) at the first of them.
- On a finished review that still holds drafts of yours, as one marked done on another instance while you drafted
  here: "This review was marked done on another instance while you had 2 drafts here. They stay until you drop them,
  and a drafted reply can still be posted as a message." Each draft keeps Delete and offers no Edit, a drafted
  withdrawal of an edit and a drafted edit of a file among them, and a drafted reply, in a thread or in the
  conversation, has Post as a message, which posts its text at once, once however often it is pressed, and then
  deletes the draft; where that delete fails, the draft stays with "Posted as a message; the draft stays until you
  delete it." in the place of Post as a message.

The head counts no files, threads or drafts: the tab Files changed counts the files, Overview's column the threads,
and Post all the drafts.

Under the head stands what the tab shown holds, of the two tabs of the bar's second line:

- **Overview**: the description, the general conversation and Done, with a side column that shows, in this order,
  the notes; Your review, which holds the mode and the number of drafts that wait with Post all; the labels, each a
  chip with a cross that takes it away, a label its product does not offer drawn dashed, and Add label, which offers
  the product's labels and takes any other words as a label too; About this review (below); the changed files, in
  the order of the file tree; the open threads and under them the threads you drafted, each marked Draft and, as an
  open thread is, "outdated" once its lines changed; and the commits of the branch, oldest first. The labels stand
  there alone: neither the head nor Files changed show them.
- **Files changed**: a file tree and one card per changed file, and one per file that holds a comment although the
  review does not change it (see [Threads](#threads)), in one list in the order of the file tree: in each folder its
  folders come first, then its files, each by the code points of their names, so that `src/review.py` comes before
  `src-old/notes.txt` and both before `README.md`. A card shows the diff as Unified or Side by side, with the changes
  only or the full file. A binary file is named and not shown. In the tree, a balloon beside a file holds the number
  of its open and drafted threads, those on the file as a whole among them.

**About this review**, in Overview's column, never folds. It holds Part of (see [Product, labels and Part
of](#product-labels-and-part-of)), every issue and project that names the review, the two the head shows among them,
since it is where they are taken away and added; "Code here" and the path of the clone of this machine where CoDuck
reads the review's code, cut at its start so that its end shows and whole in its tooltip, or "No clone of this
machine"; and a row of buttons:

- **Change base** (see [Base](#base)), which a finished review and one with no clone on this machine do not offer.
- **Change the product**, for a review named before 1.5.0, with a question mark that says how the product was found
  when the review was opened (a remote of its clone whose address is the product's origin), or that it was named
  then, or changed since. A review named by its product, its branch and its round, as `1-coduck:feature`, keeps its
  product and has no such button.
- **Copy name**, which copies the review's name and says "Copied NAME", its tooltip the name, with a question mark
  that says the name never changes; for a review named by its branch, that it is named by its product, its branch and
  its round, the first round with no number, and that it keeps its product, a review of the branch for another
  product being opened with the command; for one named before 1.5.0, that it is named by an id and the words of its
  title; and for a review made before 1.0.0, "Made from the review REPO/N".

The column is about 290 px wide in a window of 1024 px and 330 px from about 1200 px up, and no chip or button runs
past it: a title is cut with an ellipsis, its id and its dot stay, and the cross and the words "through 67" stand
inside the chip. A project reached through more than two issues names the first two and how many more, as "through
31, 32 and 3 more", every one of them in the tooltip. A control of the head or of Part of keeps the focus when the
page draws them again, as when another browser changes Part of or the window folds an entry into "+N"; where it is
gone, the focus goes to the next control, else to the heading of Part of.

A card's head, its bar, holds the arrow that folds the file, the letter of its status, its path, the counts of added
and removed lines, the open threads and the edits waiting, and at the right the switches of the view, Edit, Comment
on the file and Viewed. When the window, or the file tree beside the cards, leaves the bar too little room, it gives
way in three steps, each only when the one before is not enough: the folder part of the path shrinks first, cut with
an ellipsis, down to nothing, while the path's tooltip holds it whole; then Edit, or Continue editing, and Comment on
the file show their icon alone, with their words in their tooltip; and last the switches and buttons move to a second
line of the bar, at its right, and onto a third where one line cannot hold them. The arrow, the status and the
file's own name stay on the first line, and the name is never cut; the counts, the open threads and the edits stay
beside the name while they fit there, and otherwise start the second line, before the switches and buttons.

A message from the author's side shows a robot as its icon, whose tooltip says Agent, and one from the reviewer's
side the initial of the reviewer's name in a circle. The description and the line that names who opened the review
carry the robot too, and no word beside a name repeats which side it is.

The page shows a new reply within a second and a new commit on the branch within three seconds, without a reload,
keeping the text you are reading in place.

In a card that shows the changes only, each change has three unchanged lines around it and the other unchanged
lines are folded. A fold says how many lines it hides and opens twenty lines at a time from either side, or whole.
Its controls name what they show by the lines' new numbers, in this order: "Show lines 551 to 570", the twenty
just below what comes before the fold, "Show all 63 lines", and "Show lines 594 to 613", the twenty just above what
follows it. A fold at the top of the file has nothing over it and so no step under it, one at its end has nothing
under it and so no step over it, and one of twenty lines or fewer opens only whole. The control you click stays
where it was on the screen, so you can click it again for the next twenty. A thread, a drafted thread and a comment
you are writing have their lines and three on each side shown, as a change has, wherever they sit: in a fold, on a
change's own lines around it, or running from one into the other; the rest of a fold stays folded before and after
them, and such lines that meet other shown lines join them. The lines you open are remembered by their numbers in
the base of the review, which a commit on the branch does not move, so they stay the same lines when the agent
adds, moves or takes back a change, and they stay open while the page is open, also when the thread or comment
that sat beside them goes. A comment you cancel folds its lines again unless you had opened them.

The row above each change names its line numbers and what git finds the change is in, by git's own rules for the
file's language: the method in Python or Java, the function in Rust, the nearest heading in Markdown. CoDuck ships
an attributes file that assigns git's built-in rules by file extension and gives it to git for the diff the page
shows, in place of your own attributes file; no other git command that CoDuck runs reads it, so `coduck review pull`
keeps your attributes. `.m` files get no rules, being both MATLAB and Objective C. A repo's own attributes come
first: its `.git/info/attributes` and the `.gitattributes` files in the index of its main worktree, so a repo that
names other rules, or none, for a file gets those. The `.gitattributes` files of the branch under review count
only as far as the main worktree has them, and a `.gitattributes` in the folder the server runs in never counts.
Without rules git names the nearest line above the change that starts in the first column, such as the class
around a method. The rules change only that text, never which lines a change holds: every diff CoDuck makes uses
git's default algorithm whatever git's settings say, so for someone whose settings name another algorithm for one
of git's rule sets, threads may sit elsewhere than under an earlier version. The row is the fold nearest above its
change, and stays above the change while lines open under it; once the whole stretch of unchanged lines above the
change is open, the lines run on without it.

The arrow at the left of a card's head folds the file. When you had scrolled into the file, so that its head stood
at the top of the column, the page then shows that head at the top, with the next file under it.

**Viewed**, at the right end of the bar of every file the review changes, marks the file viewed: it shows a check
mark, the bar turns grey and the card folds, as its arrow folds it. A click on it again unmarks the file and opens
the card.
The key `v` marks the file in view, or unmarks it: the card that holds the line just under the top of the column, or
the first card below that line, which the file tree highlights as the column scrolls. A mark by `v` also puts the
folded bar at the top of the column, so that the next file comes under it and the next `v` marks that one; a held
`v` marks one file. In the file tree a viewed file has a check after its name, which is muted, and under the tree's
head a line counts the files viewed, as "2 of 5 viewed", with a small bar, and says that `v` marks the file in view
where the count leaves room for it.
When the page loads, the card of a viewed file starts folded. Once you fold or open such a card with its arrow, or
open it with a click in the tree or the address of one of its threads, its fold is yours and stays as you left it.
A mark holds while the file's two sides, the file at its path in the merge base and in the head, are those it had
when you marked it. A new head that changes the file, a change of base that gives it another old side, and a head
that removes or renames it end the mark, and a card that its mark folded opens again; a head that leaves both sides
as they were, a rebase among them, keeps the mark, and one that brings them back as you marked them shows the file
viewed again. A finished review takes marks as an open one does. A file the review does not change, and a file
opened from the tree, has no Viewed. The browser keeps the marks, in its local storage, for each review by its
opening commit, and the server knows nothing of them: two tabs of one browser share them, each showing the other's
the next time it draws Files changed, while another browser or a private window has marks of its own. When the
browser refuses to keep a mark, as when its storage is full or turned off, the file is not marked and the page says
so.

### Comment modes and Post all

The mode switch in the review bar reads Comments: Scratch or Direct. The browser remembers the choice.

- **Scratch** holds comments and edits back. New threads, replies, resolves and reopens, applied suggestions, file
  edits and their withdrawals, and description edits are drafts, marked as such, that you can change or delete. Post all
  opens the dialog "Post your review", which lists the drafts and takes an optional summary and a verdict, Comment
  or Approve, and writes all drafts in one commit, so that a waiting author wakes once. On a review that is approved
  or ready the dialog has a third choice, Comment and mark not ready: it posts as Comment does, with the mark needs
  input that ends the approval (see [The state of a review](#the-state-of-a-review)), and like Comment it needs
  drafts or a summary to post. When you choose Approve
  while threads are not resolved, the dialog says how many, lists each with a link to it, and its button reads
  "Approve anyway". A thread counts as the review will hold it once the drafts are posted: a drafted resolve
  resolves it, and a drafted reopen and a drafted new thread are not resolved. When a write still on its way
  brings a thread the dialog did not name, Post review asks again before it posts. Approving with open threads is
  allowed. While an approval would be refused, Approve is off and the dialog says why under the verdicts, as
  "Approve waits: the remote branch holds commits this clone's branch lacks: fetch the branch and read them before
  you approve."; it waits as `coduck` refuses an approval, while the remote branch holds commits the branch here
  lacks, while the two parted, and while the branch here is at another commit than the review records. Comment and
  the mark still post. The dialog follows every read of the review, so a fetch of the branch turns Approve on at
  the next one.
- **Direct** posts each action at once. On a review that is approved or ready, a composer of a comment, a reply or
  a message in the conversation has a second button beside its submit, Comment and mark not ready, which posts the
  message with the mark needs input. Ctrl or Cmd with Enter posts it without the mark.

A change of base, of the product or of the labels, a change of Part of, a note and Done act at once in both modes.
Drafts are kept on the server's disk, outside git, and survive a reload and a restart.

While Post all is on its way its button says Sending and is off, and the summary stays open to typing. A Post all
the server refuses, as one whose approval meets a review that changed since the page read it, keeps its dialog open
with the server's words, and the page reads the review again at once, so that the dialog and the review show what
came in before you post again. One refused because your drafted description met another change of the same lines
says "The description changed since you drafted yours, in the same lines. Mend your draft, then post.", with Mend
the description, which closes the dialog and opens your draft in the mending editor (see [Editing files and the
description](#editing-files-and-the-description)); its Update draft keeps the mended text as the draft, made over
the description as it is now.

### Threads

Click a line number in a diff to comment on that line; shift click another line to take the lines between too.
Or press a line number and drag, up or down, over the numbers of the lines you want, and let go: the lines between
are marked as you go, and the comment opens on them, wherever a click on a line number starts a comment: both
layouts of the diff, the full file and the source of the split view, though not rendered text. A drag stays on the
side it started on, the old or the new, and on the old side it starts only on a removed line, as a click does. Once
it is under way only the pointer's height counts: the line taken is the one of that side at that height, wherever the
pointer is from left to right, over the code, over the other side's numbers or beside the file, and where that side
has no line at that height, or the pointer is above or below the file's rows, the nearest line of that side. Near
the top or bottom of the window the page scrolls, or the split view's source does, and the lines taken follow.
Escape gives the drag up, and so do a second press and the window losing focus; none of them opens a comment. A
comment already open on the file moves to the lines you took, with what you typed in it. A drag that starts on the
code itself selects text to copy, as before. In rendered text, the
description included, the + beside a block starts a thread on the source lines of that block. Ctrl or Cmd with
Enter submits what you typed. Comments are Markdown. A thread can be on the new text of the branch, on removed
lines of the old text, on lines of the description, or on a file as a whole.

Comment on the file, at the head of every card of Files changed and in the dialog of a file opened read only, starts
a thread on the file as a whole, on none of its lines, for what concerns the file rather than a passage of it; on the
card of a file the branch deletes, it is on the file as the merge base holds it. A file's threads on the whole file
sit at the top of its card, above its diff or its lines, in the order they were opened. Such a thread follows its
path, not lines: on a file of the head it stays current while the head holds a file at that path, whatever its text
becomes, also through a rebase, and is outdated once the file is removed or renamed; on a file the branch deletes it
stays current while the merge base is the commit it was written on and the head holds no file at that path. An
outdated one sits at the top of the card of its path when there is one, and at the end otherwise, with the threads
and edits of files that have no card. A suggestion in one of its messages shows as code, with no Apply, since the
thread has no lines for it to replace. A thread on a file opened read only that the review does not change gives the
file a card of its own, as below.

A thread follows its lines through later commits, also through a rebase, as long as git's line diff keeps every
one of its lines unchanged and puts no line between them. Any change to a line of the thread, a change of
indentation or a rewrap included, a line inserted between its lines, or the removal or rename of its file, makes
the thread outdated. A thread on removed lines stays current only while the merge base is the commit it was
written against and the branch still removes those lines, so a change of base or a rebase onto a newer base
outdates it. Nothing is matched by likeness.

An outdated thread on the new text or on the description still has a place, read from the same diff that outdated
it: a line the diff keeps sits at its new number, a line it replaces sits on the lines that replaced it, and a line
it deletes sits on the line the deletion follows, or on line 1 when the deletion starts the file. The place runs
from where the thread's first line went to where its last line went, so a thread on one line of a block that was
rewritten sits on the whole new block. The page shows the thread there among the lines, as it shows a current
thread, in every view of a file and in the description: its header names the lines it sits on now, beside the
Outdated label, and below the header are the lines it was written on. A thread on removed lines has no place, and
neither has one whose commit is no longer in the clone, or whose file was removed, renamed or emptied, or is no
plain file, such as a link, at the thread's commit or at the head: such a thread is listed at the top of its file,
under "On lines that have changed since". A place is not a position: a suggestion on an outdated thread cannot be
applied, wherever the thread sits.

A file at the head of the branch that the review does not change, whether it never did or no longer does, has a card of
its own while it holds a thread, open or resolved, a drafted thread, a pending or drafted edit, or a drafted withdraw of
an edit. Its card stands among the others in the order of the file tree, and in its folder in the tree, where it shows a
plain file icon in place of the letter of its status; its head says "Not changed" in place of the counts, and it is not
counted among the changed files, in the header, on the tab, in the Overview's list and in the title of the tree. The
card shows the file in one column of line numbers: its threads sit on their lines, with three lines around each as
around a change, the rest is folded, and the folds open as in a diff. A comment starts there on a line as anywhere else,
and a Markdown file has its Rendered and Split views and its Edit button. A card without changed lines, as of a file
whose mode alone changed, says "No lines changed." above the same rows, with its threads on their lines. A binary file
lists its threads under "Threads on this file". The threads and edits of a file that is not at the head of the branch,
such as one the branch removed or renamed, are listed at the end, under "Threads and edits on files that are not at the
head of the branch", and so are a comment you are writing and a file editor you left open on a file that has no card.
While the review has no changes to show, because its branch or its base is gone or the two share no history, no file has
a card: every thread and edit on a file is listed at the end, under "Threads and edits, while there are no changes to
show", and a thread there that is not outdated shows the lines it is on, numbered where they are now.

**All files** at the head of the file tree shows every file of the head of the branch, not only those with a card.
It is there while the review has its merge base and its branch head and its clone is on this machine; on a done
review it shows the head the review recorded when it finished. It is off after every load of the page, but on a
review that changes no file, which shows the whole tree at once beside "The branch changes no files." With All files
on, every folder is a row of its own, a folder that holds a file with a card starts open and the others closed, and
a folder's files are read when you first open it, showing "Loading" meanwhile, or "The folder did not load" and why,
which the next opening of the folder tries again, and so does turning All files off and on again, for the top of the
tree too. A file without a card shows the plain file icon; a file the branch deletes stays in its folder with its D,
and a renamed file shows its old path deleted and its new one added. A click or Enter on a file without a card gives
it a card of a file without changes with every line shown, where a line starts a comment and Comment on the file
starts one on the file as a whole, and a Markdown file has Edit; the card stays while the page is open, also with
All files off, and after a load only if it holds something of the review. While the review lacks either end of its
span or its clone is missing, such a file has no card and is not read, and the words that say why there are no
changes to show stand in its place; its card comes back with the span or the clone. A link opens as a card of its
target, a binary file as a card that takes a comment on the file as a whole, and a submodule is listed and opens
nothing. When the branch moves, the open folders are read again, and a file opened from the tree that the new head
lacks loses its card. The counts of the tab, the tree's title and the files viewed stay those of the
changed files, and only a changed file has Viewed.

A comment you are still writing sits where its thread would sit. When the branch, its base or the description
changes while it is open, the page asks the server, once for each comment and each new head or description, where a
thread on its lines would sit in what the page is about to show, and draws the comment there: beside the same lines
at their new numbers while they are unchanged, at their place when they changed, and under "On lines that have
changed since" only when a thread there would have no place. While its lines are unchanged the comment moves with
them: it names them at their new numbers on the head shown, as it says above what you type, and that is what
posting records, so a comment written across a commit, or across a rebase that kept its lines, is posted on the head.
A comment whose lines changed keeps the commit and the lines you opened it on. The page draws what it read only once
it has those answers for every comment open then, unless a request for one fails or names a head that was rebased
away before any write recorded it, when that comment waits under the heading until the next read; so a comment does
not jump away from lines that stayed as they were, and what you typed, the caret and the focus stay as they were, in
every view. A shift click on another line widens a comment from where it sits now, while its lines are unchanged;
one whose lines changed opens on the clicked line alone, with what you typed. A drafted thread sits at its place in
the same way.

Every thread has an address, `/reviews/<name>/thread/<id>` on the server, and every comment in it one of its own,
`/reviews/<name>/thread/<id>/<k>` for the k-th, counted from 1 in the order the page shows them, with at most six
digits; in the conversation, whose id is `conversation`, the summary of a Post all counts as a comment.
Copy link in a thread's header copies the thread's whole address, and a click on a comment's time copies the
comment's; the page says "Link copied", and where the browser refuses the clipboard it shows the address in a field
to copy by hand. Opening an address shows the review where the thread is, unfolds it when it is resolved, and marks
the thread or the comment until your next click or key. For a thread the review does not hold, the page stays where
it is and says so; for a comment a thread does not hold, it shows the thread and says so.

In comments, notes and the description, an address of a thread or a comment on this server, under either of its
names, `localhost` or `127.0.0.1`, or written as a path from `/reviews/`, is a link to it, and a bare one shows short,
by the review's id, as `review 12 thread 0f5f6ffc, comment 2`. A click on one of the review shown moves there without
loading the page again, as a step in the browser's history: the address bar shows it, and Back returns to where you
were, the tab and the place in it, also when Back comes from another page; an entry of the history that names a tab
the review does not have, as one an earlier version of CoDuck left, shows the Overview, as a review opens. One of
another review opens in a new tab, and so does any of them in a preview or in the dialog of a file opened read only,
so that what it holds stays.

A message that a session posted for you, with `-w` (see [Posting for the reviewer](#posting-for-the-reviewer)), is
yours: it shows under your name and with your initial, not the robot, with "through NAME" in small type beside the
name, NAME being the session that posted it, and it is not marked as new. Your drafts never carry such a name.

Resolve closes a thread and Reopen opens it again. The general conversation cannot be resolved.

### Suggestions

In a comment on new lines of a file, Suggest change inserts a fenced code block marked `suggestion`, the word
after the three backticks that open it, which holds the thread's lines. Change them to what you propose. Apply
suggestion appears on a posted message that holds exactly one such block, outside any list or quote, that
changes the lines, while the review is open and the thread is not outdated. It turns the suggestion into a pending
edit of those lines, for the author to take in, and works once per message. In Scratch mode an Apply is a draft
like any other action. A suggestion can be made on any text file. It never runs, also when a block in it is marked
`run`: see [Running a block in the page](#running-a-block-in-the-page).

### Editing files and the description

The Edit button on the card of a Markdown file opens the whole file in an editor with a preview. Saving makes a pending
edit: the branch does not change until the author runs `coduck review pull` and commits the result. The file's card
shows each pending edit, which waits for `coduck review pull`, with a Withdraw button that takes it back before the
author takes it in, and each drafted edit, held until you post. Once `coduck review pull` has taken an edit into the
worktree, the page takes no further change to that file until the result is committed, and says so when you try. A draft
built on such an edit says so on its card and in the Post all dialog, since Post all cannot post it until that edit is
committed.

An edit made on top of an earlier pending edit of the same file replaces it. The page edits Markdown files only; for
other files, make a suggestion.

The description has an Edit button too. A change to it takes effect as soon as it is posted, since the description
is part of the review and not a file of the branch. While a save is on its way, the editor's button says Sending
and is off, and the text stays open to typing.

A change of the description is made over the text its editor opened on, and a drafted one keeps that text through every
update of the draft. Where the description changed meanwhile, the two changes are merged by lines: where they touch
other lines, the merged text is saved and shown at once; where they touch the same lines, nothing is saved, and the
editor becomes the mending editor. Its text holds both changes between git's markers, your lines between `<<<<<<< this
instance` and `=======` and the other change's between `=======` and `>>>>>>> the remote`, with the caret at the first
marker; above it a strip says so, with Put back my text, which gives back the text as you saved it. What you type while
the save is on its way stays: where the answer's markers were made from an older text than the editor holds by then, the
page saves what it holds again, over the same text, before it shows any markers. Save waits until no line starts with
`<<<<<<<` or `>>>>>>>` and a space, and the preview shows each conflict as a frame of its two sides, one above the
other, each labelled as its marker is. Saving makes the mended text the description, made over the description as it is
now, so that a third change meets it in the same way.

A change of the description written here that the sync held back, because a change at the remote touched the same
lines (see [Held back](#held-back)), shows on the description's card for as long as it is held: "Your change of the
description, written here at TIME, did not land: a change at the remote touched the same lines.", with Mend it and
Drop it. Mend it opens the mending editor on both changes, made over the description your change met, so that a
change made on another instance since is merged in and never undone; its save is made at once in both modes, since
it ends a write that was posted already, and the held change is dropped once the save has landed, so that a save that is
refused leaves it held. Drop it asks first, "Drop it for good? It is written nowhere, here or at the remote.", with
Keep it and Drop.

### Markdown views

A Markdown file can be read three ways: **Diff**, the source lines; **Rendered**, the rendered text with changed
blocks marked; and **Split**, the source and the rendered text side by side, scrolling together by source line. In
the split view the threads sit in the source, and badges on the rendered side open them. Fenced blocks of code are
highlighted and Mermaid diagrams are drawn: in the description, in a Markdown file's rendered and split views and in
a file opened read only, with the comments that stand inside the description or a rendered file. A comment under
Conversation, a note and a preview show a Mermaid block as its source. A click on a drawn diagram, or on the control
that shows in its corner on hover or keyboard focus, opens it large in a dialog, scaled to fit; a click that ends a
selection of its text opens nothing. There the wheel or a pinch zooms around the pointer, from the whole diagram up
to eight times that, a drag moves it, and Fit shows the whole diagram again. Tab stays among the dialog's controls.
Esc, a click that begins and ends outside the diagram's frame, the close button and Back close the dialog, and the
focus returns to the diagram's control. A click on a diagram starts no comment: the plus beside its block does, on
its source lines. Blocks of Python and SQL marked to run, and their outputs, show as [Runnable blocks and their
outputs](#runnable-blocks-and-their-outputs) says, wherever Markdown is rendered, and a comment on their lines sits
after the block and its outputs.

In every Markdown file the page shows, a readable header renders as a table of its fields (see
[The format, version 1](#the-format-version-1) for the form of a header), and a list item that starts with `[ ]` or
`[x]` renders with a checkbox, which cannot be ticked. Lines that open like a header and cannot be read show as the
Markdown they are.

Links in rendered Markdown stay inside the review where they can. A relative link is resolved against the folder
of its document, and against the root of the repo in the description and the conversation. A link to a file that has
a card opens that card on the Files changed tab; a link to any other file of the repo opens it read only at the head
of the branch. Headings get the anchors GitHub gives them. A reference in the form `owner/repo#12`
links to GitHub, and a link that leaves the repo by a relative path is shown as plain text. A link to the address of
the page of an issue, a project or a product, `/issues/NAME`, `/projects/NAME` or `/products/NAME` with nothing after
the name but an anchor, as `#` puts in (see Linking an issue under [Comments on issues and
projects](#comments-on-issues-and-projects)), opens that page in a new tab, so that the review keeps what you have
not sent; a link to a file at such a path, as `/issues/NAME.md`, still names the file of the branch.

An address written out in any text the page renders is a link, as on GitHub, when it starts with `http://`,
`https://`, `ftp://` or `www.`, or is an email address. Any other name with a dot stays text: a file's name, as
`MORNING.md` or `notes.py:42`, though `.md` and `.py` are countries' domains, and a bare domain, as `example.com`.
Such a name with a percent escape in it shows with the escape decoded, `a%20b.pdf` as `a b.pdf`.

### What is new since you last looked

Each browser remembers the version and the branch head it last showed of each review. From that the list shows
"N new" on a row, the new commits and the new actions on the author's side, notes left out, and a review shows a
dot on threads
with new messages from that side, a "New" mark on those messages, and a divider "New since you last looked" in the
commit list. When the branch moves while you have the review open, a notice names the review's
author, says how many commits were pushed and takes you to them. A browser that has not shown a review before marks
every commit and everything the author's side wrote in it as new, notes left out.

### Base

Change base, in About this review, reviews the branch against another base, for example `main` once the branch that
this one was stacked on has landed. A review whose base no longer exists, or shares no history
with the branch, shows its description and conversation and no changes until its base is changed.

### Product, labels and Part of

A review is for one product of the state repository, the first chip of its head. Change the product, in About this
review, picks another for a review named before 1.5.0: the review is of that product from then on and keeps its labels.
A review named by its product and its branch keeps its product. The labels of a review are any words, those its product
offers and others; Add label offers the product's labels first, and the cross on a label takes it away. A change of the
product or of the labels is one commit on the review, with a line in the conversation, such as "Ada changed the product
from CoDuck to Docs", the products by their titles; it changes no state, is new for no one, wakes no waiting author and
moves the review's last activity.

**Part of**, in About this review in the Overview's side column, lists the issues and projects whose files name the
review in their `reviews`, each with a cross that takes the review out of that file, and the projects that hold such
an issue, "through" it, which have no cross: their own files do not name the review. The first line of the head
shows the first two of them. Add to an issue and Add to a project pick
an issue or a project that does not name the review yet and add it at the end of that file's `reviews`, one commit on
`main` of the state repository; the review itself does not change. The review list groups reviews by these
projects, and an issue's and a project's pages list their reviews (see [An issue](#an-issue) and [A
project](#a-project)).

### The state of a review

An open review is in one of three states, read from what the review holds, its record and its history alone, never
from a clone, so that every machine that holds the same commits of the review reads the same state:

- **Approved**: the reviewer approved the branch with a Post all, the review's recorded head (see [The head the
  review records](#the-head-the-review-records)) is still the one that Post all saw, and nothing since ended the
  approval. A Post all that saw no head, because the review recorded none or was written before writes recorded
  heads, approves nothing.
- **Ready**: approved, and the author gave the ready signal, `coduck review ready`, after that Post all: nothing more is
  in flight.
- **Needs input**: every other open review.

An approval, and the ready signal with it, ends when:

- the recorded head is another than the one the approving Post all saw, so a new commit, a reset and a rebase all
  count once the review records the head they made, whatever the commits' times; a commit the review has not
  recorded yet ends nothing;
- the description or the base is another than the one the approving Post all left, by either side, a description
  drafted in Scratch mode and posted with Post all included; what that Post all wrote itself is part of the
  approval, and a description or a base changed back to what it was ends nothing;
- a message is posted with the mark needs input, by either side: in the page with Comment and mark not ready, a second
  button beside the submit of a comment, a reply or a message in the conversation in Direct mode, or the third choice of
  Post all; with the command, `coduck review reply -i` or `coduck review comment -i`, also together with `-w`.

A message without the mark ends nothing, whoever writes it: a reply, a new thread, a message in the conversation,
a Post all with the verdict Comment. Nor does any of these: a resolve or a reopen, a note, the author taking in
edits with `coduck review pull`, a change of the product, of the labels or of the clone, the remote the review names, an
issue or a project that comes to name the review or stops naming it, an edit or a suggestion applied by the reviewer
and its withdrawal, a migration, an approval, the ready signal, a commit on the base. What is new for the reviewer
does not depend on the mark: every message is new for them as [What is new for you](#what-is-new-for-you) says,
with the mark or without it. A finished review has no state.

The mark is for a message that asks something of the other side or reports something that needs their action, such
as a check that failed upstream; an acknowledgement, or a report that needs nothing, goes without it. It is recorded
as an event `needs-input` at the end of the conversation, in the commit of its message, under the writer's name and
on their side, and the conversation shows it as a line, "NAME marked the review as needing input". The page offers
it only on a review that is approved or ready. A command takes `-i` on any open review, where it changes the state
only of an approved or ready one, and a finished review refuses it. The mark is no one's word in the conversation:
which threads `coduck review show -u` lists does not depend on it.

**Approve**, a verdict of Post all, says the reviewer is satisfied with the branch as it stands. The review stays
open, so that later changes, such as a fix for a check that fails upstream, come back in the same review, and the
review needs input again. The page has no control for the ready signal: it is the author's.

Since the state is read from the review and the code from this machine's clone, the page says, wherever an open
review's state stands, when the code here is not the code the state reads. In a review's first line the mark after
the state's pill says, for the first of these that holds:

- **No code here**: this machine has neither the review's branch nor its recorded head, so the review shows no
  changes.
- **Behind the recorded head**: the branch here is at a commit before the recorded head, as when another machine
  recorded a newer one; fetch the branch to read it.
- **Not the recorded head**: the branch here is at a commit that is neither the recorded head nor after it, as after
  a rebase, and Record this head, on the line of the relation under the head, makes it the review's head; or the
  branch here stands beside a recorded head this machine does not have, as one another machine recorded and this
  clone has not fetched, and that line says to fetch it.
- **Head not recorded yet**: the branch here comes after the recorded head, or the review records no head yet; the
  server records it within seconds.
- **Remote branch is ahead**: the branch here is the recorded head, but the remote branch holds commits it lacks, so
  an approval and Done wait until the branch is fetched.
- **Remote branch parted**: the branch here is the recorded head, but it and the remote branch parted, so an
  approval and Done wait until the branch is reconciled.

Where none holds there is no mark, and a finished review has none, since it shows the span it recorded. The lists,
the Reviews list, Home, an issue's and a project's reviews and the picker of reviews, carry the first four
after the word of an open review's state, in small type, as "Approved · not the recorded head"; how the remote branch
stands is the review page's alone.

### The head the review records

A review records the span it is about, the recorded head and its merge base with the base (`head` and `mergeBase`
in `review.json`), so that what it says does not depend on the clone a machine reads: its state, its Done and what
every commit names in its trailers read the recorded span. The open records the head of the branch in the clone it
runs in. After that:

- every write of the author's side, a command's, records first, as a commit `head` of its own just before the write's,
  the head of the branch in this machine's clone where that head is neither the recorded head nor one of its ancestors
  and the clone holds the recorded head, or where the review records none; so new commits and a rebase are recorded at
  the author's next write, also one that is then refused, as a `coduck review ready` that the new head takes back to
  needs input, and a branch here that is behind the recorded head, or a clone that lacks it, records nothing;
- the server records within seconds, at each turn of its sync, as a commit `head` of its own written as `coduck`
  for neither side, the head of the branch in this machine's clone of each open review where that head comes after
  the recorded head, or where the review records none; a rebased branch and one behind the recorded head it leaves
  to the author's next write and to `head`, and where its commit does not land on what another instance wrote, it
  drops it rather than hold it back, since nobody asked for it and the next turn reads again;
- the page's Record this head, `POST /api/reviews/NAME/head`, records the branch's head in this machine's clone
  whatever it holds, made over the recorded span and the base the page showed, and is refused where they changed
  meanwhile;
- a finished review records no head: commits made after a done belong to the branch's next review.

A commit `head` is news for no one and no write of the reviewer's. One a person records, by a write of the author's
side, `coduck review head` or Record this head, moves the review's last activity; one the server records by itself does
not, since the commit time of the branch's head counts already, so that every instance reads the same activity. A write
of the author's side but `coduck review ready`, where the record names no remote for the ready signal, in a clone where
the branch's upstream is the branch of the same name on a remote, records that remote's URL and the branch first, in a
commit `remote`, as the open does; a remote of the branch's upstream that is the branch it started from, as `git
worktree add -b` sets, names none, and neither does the product's origin by itself. `coduck review ready` records
instead the remote it checked, just before its `ready`, and a ready that is refused records none (see [Saying it is
ready](#saying-it-is-ready)).

What the page and `coduck review show` show of the code is the span of this machine's clone: the branch there and its
base, where the clone has the branch as a local branch, else the recorded span, where a clone holds its commits, and a
finished review the span it recorded. The views also give the recorded span and how the head shown stands to it, so that
a page can say when the code on screen is not the code the review records.

### What is new for you

A review is new for you, the reviewer, when something happened in it since your last write on it: any write of
yours except a note and a change of the product or the labels, a resolve and an approval included. A message that a
session posted for you (see [Posting for the reviewer](#posting-for-the-reviewer)) is your word and no look at the
review: it answers the author's messages before it, and leaves every other reason as it was. The reasons, in this
order:

- **Not reviewed yet**: you have not written in it yourself. Until you do, this stands for everything the author
  did, and only your drafts can be new beside it.
- **New messages**: the author's side wrote a message, started a thread or opened one again, whatever the thread's
  state.
- **New commits**: the branch's head is another than the one your last write saw; it is new since the first commit
  at or after that write, or since the write when the head moved without one, as after a reset.
- **New description or base**: the author's side changed the description or the base.
- **Said ready**: the author's side gave the ready signal after your last write, and has written nothing since but
  a change of the product, the labels or the clone. Your
  next write takes it away, as it takes every reason, and so does the author's next write, such as the note that
  says where the work went: that is what ends it when your next step, such as opening a pull request, happens
  outside CoDuck. The review stays ready.
- **Your drafts**: you have drafts on the review.

A look that writes nothing leaves the mark; a reply, a resolve or a verdict takes it away. An open thread whose last
word is the author's is no reason by itself: once you have written anywhere in the review, it is not new. This is
read from the review alone, so `coduck review list` and other tools see the same; what this browser last showed is the
row's own "N new".

A message with the mark needs input (see [The state of a review](#the-state-of-a-review)) counts here as any
message does: the mark changes none of these reasons.

### Notes

A note is a fact about a review that nobody is asked to answer, such as where its pull request is or which review
it waits for. It is no comment and no log of what happened: what needs someone's attention is a message. A note is
Markdown of any number of lines, at most 10,000 characters. Either side adds one, and either side can change or
remove any note; a review of any state takes notes, a finished one too.

A note changes no state, is not new for you and does not count in "N new", and wakes no waiting author, but it does
move the review's activity, by which the list sorts. In both comment modes it is written at once.

The Overview's side column starts with the notes, the oldest first, each a card with its rendered Markdown and who
added or last changed it and when. A note longer than about seven lines folds, with "Show all". Add, and the pencil
on a card, open a dialog with the Markdown and its preview side by side and the button "Save note"; the bin on a
card removes the note after you confirm. In the Markdown, as in comments, `owner/repo#N` links to that number on
GitHub, and an address written out links to itself (see [Markdown views](#markdown-views)); links to other sites
open in a new tab. The list's row shows the first line
of the review's newest note, the one added or changed last, with its links working; a click on such a link does not
open the review. Notes do not show on the Files changed tab.

### Done

**Done**, under the conversation on the Overview tab, ends a review once its work has landed or is dropped. It
takes no note: add a note at any time, also after Done, to say where the work landed. Done is refused while the
reviewer has drafts, and held back while text is typed and not saved, so that nothing written is lost. Done and Mark
done in its dialog are off, too, while the remote branch holds commits the branch here lacks or parted from it, and
say why beside them, as "Done waits: the remote branch holds commits this clone's branch lacks: fetch the branch
before you mark the review done."; a fetch of the branch turns them on at the next read of the review. Pending
edits do not stop it, and the dialog says how many will never be taken in. A done review takes only messages, in
its threads and its conversation, notes, run specifications and a change of its product, labels or clone; it cannot
be opened again. Its branch is free for a new review, which gets a new name. The changes it covered are the span it
recorded (see [The head the review records](#the-head-the-review-records)), which it keeps showing after its branch
moves on, lands or is deleted; commits made after Done belong to the branch's next review.

A review marked done on another instance while you had drafts on it here keeps them, and its facts say so: each can
be deleted, and a drafted reply posted as a message, but none edited, and there is no Post all.

CoDuck does not merge. How a branch lands is ordinary git work outside it.

### Lists

Issues, the review list, Projects and the board of a project list their things in one way, and the inbox in part:

- **The search field** above the list keeps the rows whose title or name holds every word typed, in any case; on the
  review list a review's id, author, branch, product and projects count too.
- **Labels are links** on an issue's page and on a review's page: a label's words open [Issues](#issues) or the
  review list filtered by that label alone, as `/issues?label=docs`; its cross and Add label act as ever. On a row
  of Issues and of the review list a label is a link to the list with that label added to the filters shown, at the
  first page of each section: a plain click adds it in place, with no load, and a click with Ctrl or Cmd or the
  middle button opens that address in another tab. A label chosen already, and "+N", is no link; the labels of Home,
  a board, Projects and the inbox stay plain.
- **The bar** at the top of the list shows its states at the left with their counts, as Open and Closed, and a click
  on one shows its rows. At the right are its menus, as Product, Labels and Sort, and on a board the switch Only
  blocked with its count. On Issues and the review list, Product, Project and Labels are facets instead.
- **The facets** of Issues and of the review list stand in a panel at the left, as in the inbox: each value with how
  many rows pass every other filter, the words and the state included. A click on a value chooses it, and a second
  click drops it; a facet with a value chosen offers clear. Product lists the products with rows and Under no
  product; Project the projects with rows, most rows first, then by title, and In no project or Named by no issue or
  project; Labels those chosen, then the ten used most, then "Show all N labels", with a field "Find a label". A row
  must carry every label chosen. The arrow at the panel's head folds it to a button Filters, which counts the values
  chosen and unfolds it; the fold holds in the browser tab, for both lists, until it is changed.
- **Starred and Everything else**, on Issues and the review list, are the two sections of the rows the filters keep:
  those you starred, ten to a page, and the others, twenty five to a page, both in one order. Each head says how
  many rows its section holds and "1 to 25 of 41", with the page before and the next; a change of the words, the
  state, a facet or the sort shows the first page of both, and a page past the last shows the last.
- **A menu** opens a small panel with a heading, as "Filter by label", a field that narrows its choices by the words
  typed, and each choice with how many rows hold it; the arrow keys move in it and Enter picks. A menu that takes
  several choices, as Labels, stays open after a pick and keeps the rows that carry every choice; its button then
  says the one choice or how many, as "Labels 2", and a label chosen stays in the menu when no row carries it. A menu
  that takes one choice, as Product, closes after a pick, and a click on its chosen choice takes it away. Clear, at
  the foot of a panel while a choice is made, goes back to the default. Sort chooses Latest activity or Created,
  newest first, and has no field and no Clear. The Product menu, and the Product facet of the inbox, end with Under
  no product, for the rows whose `product` is empty or names no product, while such a row is there.
- **The counts** are taken through the other filters: the count of Open is of the rows that the search and the
  menus keep, and the count beside a label of the rows that the search, the state and the other menus keep and that
  carry the label.
- **The filters live in the address**, so that a reload, Back or a link keeps them, as
  `/issues?state=closed&label=docs`, or `product=none` for Under no product and `project=none` for the rows in no
  project; a filter at its default is left out, and a value the list does not know, as `state=done` on Issues, gives
  way to the default, in the address too.
- **The state of a row** of an issue, on Issues, in the inbox and on a board, is a button that opens the state menu,
  the states with what each means; a pick writes the new state at once. A review's state on the review list is a
  pill that changes nothing.
- **Rows can be checked**, on Issues, in the inbox and on a board: a checkbox at the left of each row and on each
  card, and one at the left of the bar that checks every row the filters show, on Issues every row the filters keep
  on every page of both sections, or lets them all go; it shows a dash while only some are checked, and is off while
  no row shows. A click with Shift on a checkbox gives every row from the one clicked last to this one the state
  this one takes, and `x` checks or unchecks the row marked. A click on a checkbox opens no issue. A row that the
  search or a filter hides is no longer checked. While a row is checked, the bar says "2 of 9 selected" in the place
  of its states, the second number counting every row that shows a checkbox, and offers its actions in the place of
  its menus: State, Labels and Projects, and in the inbox Add to an issue too. When none is checked, the states and
  the menus come back as they were. A redraw keeps the rows checked, an open panel, what is typed in its field and
  the focus.
- **An action** opens a panel of choices with a field that narrows them. A choice is checked when every row checked
  has it and shows a dash when some do. A pick of a label or a project that every row has takes it away from all of
  them; a pick of one that some have, or none, gives it to those that lack it, and the field offers "Add the label"
  for a new one. A state goes to every row whose state differs, and a pick of the state they all have writes
  nothing. Labels and Projects stay open after a pick and show what it changed. A choice acts once for each press:
  the second click of a double click and a held Enter do nothing. A panel closes when no row stays checked, as when
  the issues checked leave the inbox. On a board, a project names only the issues of its own list, so a child shown
  under its parent does not count as named by it, and taking the project away leaves the child where it is.
- **One action is one commit**, of one change for each row, in the order the rows stand on the page. More than 500
  rows checked are not acted on: the message says so and nothing is written. A state is given over the state the row
  shows, and a row whose state another writer changed since refuses the whole action, as a label or an issue to take
  out that is no longer there does: nothing is written, the message names the file and who changed it, the page reads
  the rows again, and the rows stay checked, as they do when a write fails. An action lasts until the page has drawn
  its rows again after the write: a pick or a move made before then does nothing, and is not kept for later. On
  Issues and a board a read after the write that fails ends the action too; on the inbox, where each write waits
  for the one before it, an action lasts until a read of its rows comes back and is drawn, and the Undo of a
  change of labels or projects ends as on Issues.
- **Undo**, in the message after an action, writes one commit that puts back what the action changed, and only
  what it changed: a state the state it was, an added label or issue taken out again, one taken out back in, at the
  place it had in an ordered list, and an issue moved back where it stood. The Undo of a message undoes the commit
  that message is about, whatever was done since. The message with Undo stays while the pointer is on it. When
  another writer changed one of those things since, a state, or the items or the order of a list, the Undo writes
  nothing and says which file and who.

A list follows every change of the state repository, by the page or by a command, without a reload: it draws itself
again in place, and keeps the row at the top of the window, the field or the control that had the focus, the caret
and what you typed. The review list keeps its bar "The list changed. Show" instead. Every page of products,
projects and issues follows changes so, and reads again whenever what it read is older than the commit `main`
points at, or than the comments refs, so that it never stays behind. When its reads fail, as while the server is
stopped, the page says so once in a message at the foot of the window, keeps showing what it read, and reads again
on the next poll; a page that has shown nothing yet says what it could not read, with the server's words. A
request with no answer within 20 seconds counts as failed: a change that ran out of time may have been written all
the same, which the page shows once it reads again.

Every change the page makes to a product, a project or an issue is one commit on `main` of the state repository,
made at once, one change at a time, on the reviewer's side, and it changes only the field, the title or the text it
names, as a command does (see [The state repository](#the-state-repository)); an action on the rows checked, a move on
a board and Accept all are one commit of all their changes. A message at the foot of the window then names the file
and the change, as `issues/448-keep-the-anchor.md: state todo becomes in progress`, or how many files one commit
changed; a change refused shows the reason there, in the command's words. A button or a link acts once for each press,
those of comments included: while its change is still being written, another click on it, or Enter, does nothing. A
comment is not written on `main`: it is a commit on the comments ref of its issue or project, and `main` stays as it
was (see [Comments on issues and projects](#comments-on-issues-and-projects)).

### Issues

Issues, the tab of the top bar at `/issues`, lists every issue that is not in the inbox and that CoDuck can read, in
a project or in none; what nobody has triaged yet waits in [the inbox](#the-inbox). The head counts them, as "461
issues", or names the pinned view the list shows, as "the pinned view Core issues", with the pencil "Rename the view"
after the name, which opens the dialog of [Home](#home) that renames it; and it holds The inbox, with its count, and
New issue.

Above the rows stand the search field, "Search the issues by title or name", and the bar: the states Open, Closed
and All with their counts, Sort, Latest activity or Created, newest first, and Pin this view. At the left stand the
facets Product, Project and Labels (see [Lists](#lists)). An issue's projects are those whose board holds it,
directly or through the issues it is a part of; In no project keeps the issues no board holds, the list Issues
showed in 1.1.0. Below the bar come Starred and Everything else, ten and twenty five to a page. The latest activity
of an issue is the newest of the last change of its file, the newest comment on it, a comment, a reply, a resolve
or a reopen by either side (see [Comments on issues and projects](#comments-on-issues-and-projects)), and the newest
file attached to it (see [Attached files](#attached-files)).

A row is one line: its checkbox, its [star](#stars), the state menu, the title cut to the line, the id, the product,
its first project, at most two labels and "+N", with a label that its product does not offer drawn dashed, "N
threads waiting" while threads of comments on it wait on you, and how long ago its latest activity was. A click on
the row or its title opens the issue. An empty Starred says "No starred issue is kept by the filters. A star on a
row, or s on the row under the cursor, puts it here.", an empty Everything else "No other issue is kept by the
filters."

The keys: `j` and `k` move a mark over the rows shown, Starred before Everything else, and turn no page; `Enter`
opens the issue marked, `x` checks it, `s` sets its star or takes it away, `/` goes to the search field and `n`
opens New issue. The address holds `q`, `state`, `product`, `project`, `label`, `sort`, `spage` and `page`. A row
that opens an issue, by a click or by Enter, is where its [way back](#the-way-back) leads.

New issue opens a dialog: the product, the title with the name it will get, the state, todo unless you choose
another, the text, and the labels, those the product offers suggested as you type and any text taken, Enter in their
field adding one. An issue made in the inbox goes there; any other shows in the list at once, marked, on the first
page of its section.

**Pin this view**, at the right end of the bar while no row is checked, pins the filters as the address holds them:
the search words, the state, the product, the project, the labels and the sort, and no page. It asks for a name, one
line of up to 80 characters other than `.` and `..`; a name that another pinned view has already, of Issues or of
the review list, or an address that another view of Issues has, is refused in words that name it, and the dialog
keeps what you typed. A pinned view has a list of its own on Home (see [Home](#home)). While the
filters shown are those of a pinned view, each read as the list reads an address, the control reads Pinned, and a
click unpins that view, keeps the focus on the control, which then reads Pin this view, and offers Undo in its toast,
as an unpin on Home does; so a view pinned with 1.1.0 reads Pinned when it opens, and shows the issues of projects
too, which `project=none` leaves out. Opening a view does what opening its address does: a product that is gone is
left out, a label no issue holds stays chosen, and the view itself stays as it was pinned. The pinned views are kept
with the pins of projects in the pins ref of the state repository (see [Where things are kept](#where-things-are-kept));
pinning, renaming and unpinning each make one commit there and move no version of `main` or of a review, and every
open page follows them, on every instance of the state repository once the sync brought them. While the pins cannot
be read, Pin this view is disabled, its tooltip saying why; while a read of the pinned views fails, the list keeps
the view it read before, with Pinned and the pencil off, their tooltip saying why, as Home does.

### Stars

A star is your own mark on one issue or one review: the star at the front of its row on Issues and on the review
list, and Star or Starred after the title on the issue's page and in the review bar. A click sets it or takes it
away, and so does `s` on the row under the cursor. A starred issue or review stands under Starred in its list while
the filters keep it, also once it is closed or finished; one the filters hide stands in neither section.

A star moves no version of `main` or of a review: the stars are kept with the pins in the pins ref of the state
repository, one commit for each star set or taken away, so every browser and every instance of the state repository
shows the same ones, and every open page follows a star set elsewhere at its next poll. A star of a name that the
list lacks, as of a review whose ref is gone, stays in the pins and shows nowhere, and the thing shows starred again
once it is listed again. While the pins cannot be read, both lists show every row
under Everything else, Starred says why in the place of its rows, and every star is disabled, its tooltip saying
why.

### An issue

`/issues/NAME` shows one issue. From the top:

- When something in its file does not fit, a notice names each problem with its line, as "Line 8: children names
  99-x, which is no issue", and says that CoDuck shows the file as written and repairs nothing.
- While an issue it is blocked by is open, a notice says so with those issues; when it is in a loop of `blocked-by`,
  the notice also names the loop, as "20 is blocked by 21, which is blocked by 20".
- The head: the state, a button that opens the state menu; the title with its id, its [star](#stars), Star or
  Starred, and a pencil that edits it in place,
  Enter saving and Escape giving up; the product with Change, which gives the issue another product while its file
  stays where it is and keeps its labels; the name, which a click copies; who made the issue and
  who changed it last, and when; and for an issue in the inbox, "Triage it in the inbox", which opens the inbox at
  the issue.
- The text below the title, rendered as Markdown, where lines at its top that read like a header are text: only the
  file's own header is one. Edit, or Write a text when there is none, opens the Markdown beside its preview, under
  the captions Markdown and Preview: Save, or Ctrl or Cmd with Enter, commits it, and Cancel gives it up. A link in
  the text to a file of `issues/`, `projects/` or `products/` opens its page, and so does a link to the address of
  such a page, as `/issues/NAME`, the link that `#` puts in. A link to the address of a thread of an issue or a project,
  or of a comment in it, as `/issues/NAME/thread/ID` or `/issues/NAME/thread/ID/2`, or to that address in full on this
  server, opens that thread; on the page of that issue or project, not in the inbox's preview, a plain click moves to it
  in place, marking it as its address does, and Back puts the page back as the reader left it, the text and the
  threads folded as they were and the link where it stood; a click on a link to the thread the address names already
  marks it again and adds no step to go back over; a link by the thing's full name does, by its short name it opens
  the address. On a project the address of a thread shows the brief, whatever tab was shown, and on another tab the
  address is the project's own. A bare address in full shows as "issue ID thread T". A link to any other path is
  plain text marked "not in the state repository", and a web address stays a link.
- "The header of the file, as written", folded: every field, a field the format does not name too. The `twin`, the
  `milestone` and the `assignees` of an issue have no control of their own yet: they show there as written, and the
  line above the fields counts them with those the format does not name.
- The comments on the issue, under its text and its header; see [Comments on issues and
  projects](#comments-on-issues-and-projects). A long text is folded above them.

An editor of a title or a text saves over what it opened with. When another writer changed a text while the editor
was open, in other lines than you did, Save merges the two by lines, as git merges, and saves the merged text. When
you both changed the same lines, or another writer changed the title, Save writes nothing and the editor stays open
with what you wrote: a line says that the file has another text, or another title, since you opened it, the text
editor with Show the stored text and the title with the stored title, and Save again replaces the stored one with
yours, Cancel keeping it. A second Save while the first is under way
waits for it, and does nothing when it would save the same. A save that is refused after its editor closed, as when
you left the brief for another tab, says so in a message with the file's path. These editors work so for an issue,
a project's brief and title, and a product.

A column at the side holds the labels first and then one section per relation, each with its count and a question
mark that says where it comes from:

- **Labels**: the labels of its file, each with a cross that takes it away, and Add label, which offers the labels of
  the product first and takes any text; for an issue CoDuck cannot read, "CoDuck cannot read its labels."
- **Part of**: the projects that name the issue in their `issues` and the issues that name it in their `children`,
  read from those files. Add to a project, which offers the open projects, and Add to an issue, which offers the open
  issues, change that other file, never this one.
- **Children**: the issues of its `children`, in their order, each with its state menu and arrows that move it up
  and down. Add issue adds an existing issue at the end; New issue makes a new one, proposed, as its child.
- **Reviews**: the reviews of its `reviews` field, in their order, each with its state, its title and id and its
  product, a link to the review; a name that is no review of the state repository shows as "not here" and stays in
  the file as written. Add review finds any review, of any product, by the words of its title, name, product or
  branch, and adds it at the end. Its list shows the open reviews first, the latest activity first, then under a
  line Finished the finished ones, newest first; typing narrows both parts and keeps them, and the list is wide
  enough for a long title.
- **Blocked by**: the issues of its `blocked-by`, each saying whether it still blocks, as "blocks it" or "no longer
  blocks: complete", and Add issue.
- **Blocks**: the issues that name this one in their `blocked-by`, read from those files; Add issue writes this issue
  into the `blocked-by` of another.
- **Pull requests**: the names of its `pull-requests` field, each a link to the pull request on GitHub, and one in
  another form than `owner/repo#N` marked as such. CoDuck reads nothing of a pull request itself.

A row of Part of, Children, Reviews, Blocked by or Blocks has a button "More", three dots that show while the
pointer is over the row or the row has the focus, and always on a screen without a pointer that hovers. It opens a
menu that says which file a removal changes, and Remove, which takes the name out at once. A name that leads nowhere
shows as "not found", or for a review "not here", and is taken out the same way.

An issue CoDuck cannot read shows its problems and its file as written, its state as "cannot be read", and no control
that would rewrite its file: no state menu, pencil, Change, labels or text, and in place of the sections of what it
names a line that says CoDuck uses none of its fields. Part of and Blocks keep their Add buttons, since they change
other files.

The page follows a change made anywhere, and keeps your place, an open editor and what you typed in it.

### The inbox

The inbox, the icon of the top bar at `/inbox`, holds every issue in the state `inbox`, of every product, to triage
them one after the other. The head counts them and holds Report an issue, which opens a dialog with the product, the
title, the text and the labels, and makes the issue in the inbox. The page has three columns:

- **The facets**, at the left, narrow the list: Product, with "Under no product" for the issues whose `product`
  names no product; Label, where an issue needs every label chosen; Reported by, who made the issue, as the history
  of the state repository says; and Projects, In a project or In no project, since an issue can be on a board and
  still be in the inbox. Each count is of the issues that the other facets keep. Above the list, a field filters by
  the words of the title or the name, and beside it each filter chosen shows with a cross, and Clear all.
- **The list**: the issues the filters keep, by product or in one list, the newest or the oldest made first. A click
  on one shows it. A row shows the marks of its open threads and of those waiting for you.
- **The preview** of the issue shown: Accept and Cancel; Add label, Add to a project and Add to an issue; its title,
  its name, Open the issue, its product, its labels with their crosses, what it is a part of, who reported it and
  when, its problems, its text and its comments, as on the issue's page. A comment there leaves the issue in the
  inbox.

Accept gives the issue `todo`, and Cancel opens a dialog that gives it `cancelled`, not done and not to be done.
Either way the issue leaves the inbox, and the next issue of the list is shown, or the one before it when there is
no next. The dialog of Cancel offers a field and a few words for why. A why becomes a comment of yours on the whole
issue, a thread in its comments ref and not in its file: the state is set first, and the why is posted after it,
and the message that names the change says so; a why of white space alone is none, and only the state is written.
When the why is refused, the state stays set and the triage goes on, the message says that the comment why is not
written and why, and the why waits as the text of a new comment on that issue, on its own page, for you to post or
cancel. Undo leaves a posted why: resolve it if it no longer holds. A message names what was written and offers
Undo, and the head counts the issues
triaged since you opened the inbox, with Undo the last, which puts the last of them back in the inbox, one after the
other, each with a commit of its own. An undo acts only while the issue still has the state the triage gave it: when
someone changed its state since, it writes nothing and says which state the issue has now and who changed it. A
label, a project or a parent given from the preview leaves the issue in the inbox. Each write waits for the one
before it, so that `a` pressed twice accepts two issues in turn, while `a` held down accepts one.

Issues of the list can be checked, as on every list (see [Lists](#lists)); a click on a checkbox leaves the issue
shown as it is. While one is checked, the head of the list offers State, with Accept and Cancel, Labels, Projects and
Add to an issue, which makes each checked issue a child of the open issue picked, and the keys of triage act on the
issues checked: `a` accepts them all in one commit, `c` opens the dialog "Cancel N issues", which cancels them in one
commit and posts a why on each, and `l`, `p` and `m` open the panels Labels, Projects and Add to an issue. An issue
that left the inbox while the dialog was open is left out. When the write fails or is refused, the dialog stays open
with its why; a why that is refused on some issues is said in the message, also when no state was written. The count
of issues triaged, and what Undo the last and `u` put back as one commit, hold only the issues whose state the triage
changed. The Undo of a message puts back the triage that message is about, whatever was done since; Undo the last and
`u` put back the last. An Undo that another writer's change refused writes nothing, says who, and is gone. The buttons
of the preview still act on the issue shown. Escape, while no menu or dialog is open, lets every checked issue go.

The address keeps the facets, the words, the grouping, the order and the issue shown, as
`/inbox?label=defect&sort=oldest`.

### Projects

Projects, the tab of the top bar at `/projects`, lists the projects of the state repository in one list, the latest
activity first: the activity of a project is the newest change of its file or of an issue on its board, or the newest
comment on the project or on one of those issues, or the newest file attached to one of them. The bar has Open and
Closed, Product, Labels, and Sort: Latest activity or Created. A row shows the title and the id, its pin, the product
and the labels, a bar of the issues on its board by state with how many are open and how many complete or cancelled, "N
blocked", a link to its board showing only the blocked issues, or "none blocked", and when it was last active and by
whom, a comment included. The projects CoDuck cannot read stand apart, under the open ones, as "Files CoDuck cannot
read", each with its first problem.

**Pins.** The pin on a row pins the project, and a second click takes the pin away. Pinned projects stand as tiles
at the top of Projects, in the order you pinned them, and they stay in the list too.
The pins are yours and kept in the state repository, in its pins ref (see [Where things are
kept](#where-things-are-kept)), so that every browser and every instance of the state repository shows the same
ones; a pin is one commit there and moves no version of `main`. A pin of a name that is no project, as of a project
whose file was taken away by hand, shows as a tile "not found" with a pin to take it away, and a pinned project
CoDuck cannot read as "cannot be read". When the pins themselves cannot be read, as after a slip in a commit made by
hand or pins a newer version wrote, Projects and a project's page still show every project; Projects says why in
place of the tiles, and a pin says the same when pressed, until the pins ref is mended. A project's pin
is a push pin drawn tilted; a pinned view has the same pin with a list at its foot, on Pin this view, in the head of
the Reviews list or Issues at a pinned view and on the heads of Home's lists of views.

**New project** opens a dialog with the product, the title with the name it will get, and the brief, and makes the
project open, with no issues yet.

### A project

`/projects/NAME` shows one project. Its head holds the state, Open or Closed, as a button that opens the state menu,
the title with its id and the pencil, the product, the labels with Add label, the name and the history, as an
issue's head does, then Pin or Pinned, and Close the project or Open again. The page has a Change for the product
of a project, and `coduck project set PROJECT product` gives it another too. Closing a project changes none of its
issues: a closed project says so above its head, with how many of its issues are still open, and can be read,
changed and opened again. Under the head a bar shows the issues of its board by state, "N blocked", which shows only
the blocked ones on the board, and, when the project or its issues name reviews, "K open reviews of N", or "N
reviews named, none in this copy" while none of them is a review of the state repository, which opens the Reviews
tab.

Three tabs follow, Board, Brief and Reviews, which the keys `1`, `2` and `3` choose too and the address keeps, as
`?tab=brief`.

**The board** shows the issues the project names in its `issues` field, in one of two layouts, In order and By
state, which the address keeps as `layout=state`:

- **In order**: the issues in the project's order, each with its children under it, as deep as they go. The arrow
  before a parent folds its children and unfolds them; Fold all folds every parent. A row has the state menu, the
  title and the id, the labels, the product when it is not the project's, "Blocked by N", "also in the inbox" for
  an issue in the state `inbox`, its open reviews (those whose issues include it, the latest activity first: two,
  each a small link with how far it is, as "Needs input 12", "Approved 14" or "Ready 15", and "+N" whose tooltip
  names the others), and Accept on a proposed issue. A row can also stand in the place of an issue and
  say why: a name that leads nowhere, an issue shown above, since a board shows each issue once, the place where a
  loop closes, or an issue CoDuck cannot read.
- **By state**: a column for each open state chosen, which says what the state means, and one column Closed with a
  part for each closed state chosen. Each issue the project names itself is a card in the column of its state, with
  its children as a count, "N open reviews" whose tooltip names them, and, as on a row of a list, "N problems" when
  its file has any; names that lead nowhere
  stand in a strip above the columns.

The bar of the board has Open and All with their counts, Only blocked, Labels and State. Open, All and the State
menu are one filter: Open shows the five open states, All the seven, and the State menu any of them, which the
address keeps as `state=all`, as one `state=` for each state chosen, or as `state=none`, where the board shows
nothing and says to choose. Only blocked keeps the open issues that an open issue blocks, and Labels those that carry
every label chosen. Every count is of distinct issues, children included, through the other filters. In order, a
row that does not match still shows, dimmed, while a row under it does. While the board is filtered a line says so,
with Clear the filters, which goes back to Open.

Rows and cards can be checked, as on every list (see [Lists](#lists)); Select all leaves out a dimmed row, which shows
only for a row under it and can still be checked by hand, and takes the rows under a folded parent. In order, a row
has a grip at its right: dragged by it, the row moves within its own list, the project's `issues` or the `children` of
its parent, before or after the row it is dropped on, and a drop on a row of another list writes nothing. `Shift+J`
and `Shift+K` move the row marked past the next or the previous item of its list that the board shows, stepping over
those the filters hide, and say so when it is the last or the first already. By state, a card dragged anywhere but by
its controls and dropped on a column, or on a part of Closed, takes that state, over the state it had when the drag
began, so that a card another writer changed meanwhile is refused and the message says who; dropped on its own column
it writes nothing. A drop the board did not start, as of a file from another program, writes nothing, also after a
drag that a redraw cut short, and a click at the end of a drag opens nothing. Accept all, while an issue the board
shows is proposed, gives every proposed issue that the board shows under its filters `todo`, and its words count
those. Each of these is one commit, and its message offers Undo, which moves an item back before the item that
followed it, or gives a card back its state. A move or a drop made while the last one is written, or before the board
is drawn again, does nothing. Moving an issue to another parent is not offered.

Accept gives a proposed issue `todo`. Add issue finds any issue, of any product, by the words of its title or name,
and adds it at the end of the board; or it takes the title of a new issue, which a dialog then makes, proposed, of
the project's product unless you choose another, and adds to the board in the same commit. Such an issue shows on the
board marked as proposed, and never in the inbox. A row and a card show the marks of the issue's open threads and of
those waiting for you.

**The brief** is the text below the title of the project's file, rendered, with Edit, which opens the Markdown beside
its preview, as on an issue. Under it are the comments on the project (see [Comments on issues and
projects](#comments-on-issues-and-projects)), and the tab Brief counts the open threads.

**Reviews** lists the reviews the project names in its `reviews` field, under "Named by the project", in their
order, each with its state, its title and id and its product, and a cross that takes it out of the project's file;
Add review there finds any review, of any product, in the list an issue's Add review shows, and adds it at the end.
Under "Through its issues" stand the reviews that the issues on its board name, children included, which are taken
out on those issues' pages. A row in either part says "named by" with the issues on the board that name the review,
in the board's order, two of them and "+N" whose tooltip names the others. A name that is no review of the state
repository shows as "not here" and stays in the file as written.

A project CoDuck cannot read shows its problems, its file as written and its head, and no board and no control that
would rewrite its file.

### Comments on issues and projects

An issue and a project take comments in threads, as a review does, but a comment is posted at once: there is no
Scratch mode, no draft and no Post all. It is kept in the comments ref of the issue or the project, not in its file
(see [How comments are kept](#how-comments-are-kept)), so it changes neither the file nor `main`, but it is the
thing's latest activity.

- **The comments section** stands under the text and the header of an issue, in the inbox's preview under the
  issue's text, and on a project's tab Brief under the brief. Its head, "Comments", on a project "Conversation",
  counts the threads, as "2 open threads, 1 resolved", or says "none yet". It holds the threads on the whole issue
  or project and those on lines that no block of the text shows, as lines of the header or an outdated thread
  without a place, the oldest first. Under them a field, "Comment on the issue" or "Comment on the brief", takes
  Markdown, and Comment starts a thread on the whole thing.
- **A comment on a passage.** Each block of the text shown, a paragraph, an item, a heading, a quote, a block of code
  or a table, has a button that comments on the words you selected in it; with no selection, on the block's first
  sentence, a code block's first line or a table's first row. The thread is on the lines of the file those words
  stand on, counted over the whole file with its header. Where the text shown cannot tell those lines, because a
  code span or a link's title runs across a line break of the file and shows as a space, it is on the lines of the
  paragraph or the item that holds the words, up to the last line of its own words, without the blocks nested in
  it. Either way it quotes the words on one line, cut
  at 300 characters. It sits after the last block that holds one of its lines, and the words are marked in the
  text. Opening the composer of a passage closes those of other passages that hold no words. The button shows, and a
  thread on lines sits under its block, only while the text and the comments shown were read at one commit of
  `main`; when they were not, the buttons are off, those threads stand in the comments section, and the page reads
  both again. That holds for a moment after a commit by anyone, and after a post whose read of the comments names a
  newer commit than the text shown, until the text's own read answers; once both are of one commit the buttons are
  back, so a commit that leaves the text as it was, as a change of another issue, takes no button away for longer,
  in the inbox's preview too.
- **As `main` changes**, a thread on lines follows them as a review's thread follows its branch: while they are
  unchanged it sits where they are, and once one of them changes it is outdated and sits at its place, where the
  diff put them, or in the comments section when it has none. A comment on lines that changed since the page read
  them is refused as outdated at once, and its composer keeps what you wrote and says to select the words again; on
  lines that only moved it is taken, and sits where they are now. While you edit the text or the brief, the threads
  on its lines stand in the comments section, and go back under their blocks after.
- **Reply, Resolve and Open again.** Write a reply opens a field in the thread, Reply posts it, and Cancel closes it
  and writes nothing. Resolve marks the thread "Resolved" and folds it at once to one row, as a resolved thread on
  lines of a review folds: the row says where the thread is and "Resolved", the author and the first words of its
  first comment, and how many comments it holds. A click on the row, or Enter or Space while it has the focus,
  unfolds the thread in place, with Open again in place of Write a reply and Resolve, and the same folds it again.
  What you unfold stays unfolded until the page is loaded again: through every read of the comments, while the
  inbox shows another issue and comes back, and from Brief to Board and back. Open again shows the thread unfolded.
  Every resolved thread shows folded so, under a passage of the text, in the comments section, in the inbox's
  preview and on the tab Brief, but for one whose reply field is open, with words or without: that thread shows
  unfolded with the field and offers no fold. Opening a reply field, typing in it, posting from it and cancelling it
  each keep the thread unfolded after the field is gone, until you fold it or resolve it with no reply field open;
  so a thread another writer resolves while you look at it folds only when you had not unfolded it or opened its
  reply. When you press Resolve with a reply field open, an empty field closes and the thread folds at once, while
  a field that holds words stays, with them, and the thread stays unfolded, also after the reply is posted or
  cancelled. An open thread folds from its chat icon, which shows the arrow of a fold under the pointer or the
  keyboard's focus, to the same row without "Resolved", and the row unfolds it; it stays folded until it is unfolded,
  its address is opened or the page is loaded again, also when it is resolved and when a comment comes in, which the
  row counts, a comment of the agent's side marking it with the dot of news; the reader's last fold or unfold of a
  thread holds when another writer resolves or reopens it after, so a thread unfolded stays unfolded when another
  resolves it and a resolved one folded again stays folded when another reopens it, while the reader's own Resolve
  folds it at once, as above; Open again shows it unfolded, and a thread whose reply field is open offers no fold. The
  thread shows a resolve and a reopen each as a line,
  "NAME resolved the thread" or "NAME reopened the thread". Ctrl or Cmd with Enter in a field posts it, and every one of
  these acts once for each press. Folding writes nothing: the counts of the head, what
  `coduck issue comments` and `coduck project comments` print and the comments ref stay as they are. A comment of
  white space alone sends nothing. A reply whose thread is gone stays, with its words, in the comments section under
  "Your reply in thread ID": its post is refused with the server's words, and Cancel takes it away.
- **What you type and do not send** is kept for this tab, for each composer, until you post it or cancel it:
  through a redraw, a reload, a link you follow and Back, a move to another issue of the inbox and back, and an
  issue that leaves the inbox, whose words then show in its composer on the issue's own page. A composer belongs to
  its one thing, so a post on one issue never empties or fills the composer of another, and the focus never moves
  into another issue's composer.
- **Linking an issue.** Typing `#` in a field where a text of the state repository is written opens a list of
  issues under the line you type on, and the words you type after the `#` narrow it. The fields are those of
  comments, of the text of an issue, a project or a product, of a review's description, notes, threads, replies,
  messages and the summary of Post all, the Text or Brief of a dialog that makes an issue or a project, and the Why
  of the inbox's Cancel. The list holds every issue whose name and title hold every word, in any state, those of the
  inbox and the closed ones too: an issue whose id is the words first, then those whose id starts with them, then
  the rest, each part with the open issues first and then the newest. It shows at most 8, each with the dot of its
  state, its title on one line and its id, a closed one greyed, and says "No issue has these words." when none
  fits. The arrows down and up move the mark, and Enter, Tab or a click puts the issue in as a Markdown link to its
  page, `[TITLE](/issues/NAME)`, in the place of the `#` and the words, with the caret after it; the link opens the
  issue's page wherever the text is shown. Escape closes the list and leaves what you typed, and so do a space right
  after the `#`, a space after words that fit no issue, a line break, a click elsewhere and a move of the caret out
  of the words; after Escape or such a space, typing on there opens it no more. A `#` opens nothing after a letter,
  a digit, `/`, `:`, `&` or another `#`, as in `C#` or an address's `#top`, nor at the start of a line until a letter
  or a digit follows it, so that `# ` and `## ` start a heading, nor inside code. The list changes nothing but what
  a choice puts in.
- **Waiting for you.** An open thread whose last word a command wrote, on the agent's side, says "waiting for you".
  A message that a session posted for you with `-w` is yours, and leaves nothing waiting. The rows of the inbox,
  and the rows and cards of a board, show "N open threads" while any is open and "N waiting for you" while any
  waits, the rows of Issues "N threads waiting" while any waits, and the tab Brief of a project counts the open
  threads on it.
- **The mirrored thread.** An issue that has a twin, the field `twin` of its header, can have one thread that is
  marked as mirrored: its messages are also the comments of the twin, and every other thread of the issue stays
  local. The reviewer starts it on the page, in one of two ways, each offered only on an issue that has a twin and
  no mirrored thread yet. "Mirror this thread", a checkbox in the foot of the field of a new comment, posts that
  comment as the first message of the mirrored thread. Mirror, in the foot of an open thread on the whole issue,
  marks that thread, which sends all its messages. Either way the message at the foot of the window confirms the
  request, as "requested this thread (3 messages) to be mirrored". No command starts a mirrored thread. A thread on
  a passage has no Mirror, and a resolved one has it once it is open again. The mirrored thread stands in a block
  of its own above the other threads of the comments section, headed "Mirrored thread", with "Mirrored" in its
  head; it folds from its chat icon and unfolds from its row as every open thread does, and has no Resolve, since
  a mirrored thread does not resolve. A message in it says "not synced" until it holds the address of its comment,
  which the GitHub sync writes once it has posted the message. A comment that arrived from the twin is a message
  under the GitHub login of its author, at the time it was written there, and the messages of the thread stand in
  the order of their times. That order is for reading alone: the thread waits for you when the message that came in
  last is the agent side's, whatever its time, and the address of a message names it by its place in the order the
  messages came in, so it leads to the same message whatever arrives later. A message that an edit changed shows
  "Edited: 1 earlier version", or the number of them, which unfolds its earlier texts, the oldest first. "Mirror
  this thread", once ticked, stays ticked when a mirrored thread appears before you post, as after a comment
  arrived: the post is then refused in the server's words, and a post without the tick makes a local thread. A
  project has no twin and no mirrored thread. While the issue has no twin, as after `twin` was emptied, the thread
  keeps its place, its mark and its messages, and a reply sent to it is refused in the server's words, which its
  field shows with what you wrote. So is a message of more than 65536 characters, in the mirrored thread or as the
  first message of one, and Mirror on a thread that holds such a message: GitHub says that a comment holds no more.
- **A long text** of an issue, of more than 2,400 characters, is folded, so that its comments stay in reach: "Show
  the whole text, N lines" shows it, and "Fold the text" folds it again. A text that holds an open composer, of a
  passage or of a reply to a thread under a block, is shown whole and offers no fold.
- **Addresses.** Every thread has an address, `/issues/NAME/thread/ID` or `/projects/NAME/thread/ID`, and every
  message in it one of its own, with `/K` after it for the k-th, counted from 1. The time of a message is a link to
  its address: a plain click copies the address, and the page says "Copied" with it, as on a review; with Ctrl or
  Cmd it opens as a link. Opening an address shows the issue, or the project on its tab Brief, at the thread or the
  message, and marks it until your next click or key; a resolved thread shows unfolded, and a long text unfolds when
  the thread sits in it. When the thing
  holds no such thread or message, the page says so, as "This issue holds no thread 5be07d21.", and shows the thing.

A post, a Resolve and an Open again show in their place once the server has answered the write and the page has read
its watch after it, drawn from one read of the comments made then, without waiting for the page to read again the
rest of what it shows; the words of a post leave its field in that same moment. While a post is on its way, its
button says Sending and nothing more is posted from it, by a click or by Ctrl or Cmd with Enter, and the button of
its paragraph pressed again leaves it as it is; what you type in its field meanwhile stays there after the post. A
message at the foot of the window names each write once, as "the comments ref of issue 448-keep-the-anchor: a new
comment", "a reply", "thread resolved" or "thread opened again", once the comments the page read hold it: with their
draw where they are shown, and at once where they are not, as after the inbox moved on to another issue; messages
given at one moment show as the last of them. When the read after a write fails, the words of the post leave its
field all the same, since the server holds them: the page says that the read failed, and names the write once a
later read shows it. A post that is refused says why in its composer and keeps what you wrote. The page follows
comments written anywhere, by a command too, without a reload, and keeps what you are writing, the caret and the
focus. When a first read of the comments fails, the section says so with the server's words; when a later one fails,
the threads and the marks on rows stay as they were, a message at the foot of the window says so once for a run of
failures, and the page reads again on the next poll. When the comments ref cannot be read, the section says why in
the server's words and shows no thread, no button of a block and no empty composer; a composer that holds words
stays, with them, and the threads come back without a reload once the ref can be read again.

### Products

Products, the fourth tab of the top bar, at `/products`, holds a card for each product: its title and id, its origin
as a link, or "No repository yet", how many labels it offers, and four counts, each a link to a list narrowed to the
product: its issues in the inbox, its open projects, its open issues in no project, which links to Issues with
`project=none`, and its open reviews, as "2 open reviews", which links to the review list with `product=NAME`, its
tooltip as "2 open of 3 reviews of this product"; a count of 0 is a link too. A product CoDuck cannot read is
listed by the name of its file, with its problem. The counts of reviews are those of the review list's Product
filter: a review CoDuck cannot read counts on no product, and so does one under no product. Add a product opens a
dialog with the title, the name it will get, and the origin, and warns, without refusing, when another product has
the same origin.

`/products/NAME` shows one product:

- its title with the id and the pencil, its name and its history;
- its origin, a link when it starts with `http://` or `https://`, with Change, or Set the origin while it has none,
  and Remove the origin; saving an empty origin removes it too;
- the tiles Inbox, Projects, Issues and Reviews, each a link to the list narrowed to the product; Reviews counts its
  open reviews, "open, of 3", and opens the review list at Open. The four stand in one row, and two by two in a
  window narrower than 900 pixels. Under them stands how many of its issues are open, of all of them;
- its text, with Edit;
- the labels it offers, each with how many of its issues and projects carry it and a cross that stops offering it,
  and Offer label; then "In use, not offered", the labels its issues and projects carry that it does not offer, each
  with "offer", so that a label written with a slip stands out.

A product CoDuck cannot read shows its problems and its file as written, and no control.

### Problems

Problems, from the settings menu of the top bar at `/problems`, lists what CoDuck could not use as written in the state
repository, the problems that `coduck state problems` prints (see [What does not fit](#what-does-not-fit)). The head
counts them, as "4 problems in 4 files or folders", or says that nothing is wrong, and the button "Show them as `coduck
state problems` prints them" shows the lines the command prints. Under a row of chips, each of which goes to its group,
the problems stand in groups, in this order: Files that are no text, A header CoDuck cannot read, A field CoDuck cannot
use, A state CoDuck does not know, A product that is not found, A name that leads nowhere, Files that are no product,
project or issue, A folder that is no folder, and Reviews CoDuck cannot read, a review ref whose name follows no rule,
that holds no review, or whose review is in a format this version does not read. Each group says what its problems are,
and each problem names its file and its line, its words, a link to the thing it belongs to, the name that leads nowhere
where there is one, and what CoDuck does meanwhile.

The loops of `children` and of `blocked-by` follow, under Loops, each as the chain of its names that ends with the
first again. A loop is no problem of a file, and the count leaves it out; the page lists the first 100 loops and
says when there are more. An address such as `/problems#reference`, with the name of a group, opens at that group,
and `/problems#loops` at the loops.

### The way back

On the page of an issue and of a review, a line under the top bar leads back to the view that opened it in this
browser tab, as "← Issues: starred", with "3 of 12" and the previous and the next of that view's rows. A view opens a
thing when one of its rows does, by a plain click on the row or its title, or by Enter, and then records its
rows, all its pages: a section of Issues or of the Reviews list, a list of [Home](#home), a project's board as it
stands in its layout, folded children left out, or its tab Reviews, the inbox, and a section of the page of an issue:
its Reviews, Children, Part of, where only its issues count, Blocked by and Blocks. A row that leads nowhere, a name
that is not found or a review that is not here, is none of its rows. A click with a modifier key or the middle button
opens the thing in another tab and records nothing, and this tab keeps the origin it had. The label is "Issues" or
"Reviews", or the name of the pinned view the address is, with ": starred" for Starred and, without a pinned view,
what the filters keep, as "Issues (closed, labelled page)" or "Reviews (new for you)"; or "Home: Core work" for a list
of Home, "TITLE: board", "TITLE: reviews", "The inbox", and on an issue's page "Issue 67: reviews", "Issue 67:
children", "Issue 67: part of", "Issue 67: blocked by" and "Issue 67: blocks". The chips of where a review belongs,
under its title, and the links of About this review record nothing; the browser's Back leads back from them.

The tab keeps that origin until a row of a view opens a thing again: a review's tabs, files and threads, the previous
and the next, a link from one thing to another and a reload keep it. A thing that is not among its rows, as one the
search led to, and a thing with no origin, show the thing's own place alone, with no count, and the origin stays for
the next thing that is among its rows. An issue's own place is its first project's board, else the inbox for an issue
in the inbox, else Issues. A review's own place follows the first of what names it, as the line under its title shows
them: an issue that CoDuck reads comes before a project, and an issue on the board of exactly one project stands with
that project. With a project it is that project's tab Reviews, "TITLE: reviews"; with an issue alone, on no board or
on several, it is that issue's page, "Issue 67: reviews"; with neither it is Reviews.

The way back loads the view's address and brings the row back: Issues and the Reviews list show the page that holds
it now, with the row under the cursor; a board puts its cursor on it, the tab Reviews marks it, the inbox shows the
issue, and an issue's page marks the row in the section the label names and brings it into sight, as the review's row
in Reviews on the way back from a review's own place. A row that is gone leaves the view as its address holds it.
After the way back lands on an issue, the issue shows its own place, since the tab keeps one origin. The browser's
Back stays as it is. The origin is kept in the browser tab's session storage alone; where the storage is full or off,
the line shows the thing's own place. An origin kept by an older version in a shape this one does not read counts as
none.

### Addresses

These are the addresses of the page:

- `/`, [Home](#home);
- `/reviews`, the review list, with its filters in the query, as `/reviews?project=NAME` for the reviews of one
  project; `/` with a query, an address of the list before 1.3.0, goes on to `/reviews` with the same query;
- `/reviews/NAME`, a review; `/reviews/NAME/thread/ID` and `/reviews/NAME/thread/ID/K`, a thread and a comment in it
  (see [Threads](#threads)); `/reviews/NAME/blob/PATH`, a file of the review, at its card or read only;
- `/issues`, `/inbox`, `/projects`, `/products` and `/problems`;
- `/held`, the actions written here that did not land (see [Held back](#held-back)), and `/held#held-ID` at one of
  them;
- `/issues/NAME`, `/projects/NAME` and `/products/NAME`, one thing;
- `/issues/NAME/thread/ID`, `/issues/NAME/thread/ID/K`, `/projects/NAME/thread/ID` and
  `/projects/NAME/thread/ID/K`, a thread of comments and a message in it (see [Comments on issues and
  projects](#comments-on-issues-and-projects));
- `/linked?url=ADDRESS`, CoDuck's view of a file of a repository on github.com that a text links (see [Links to
  files of other repositories](#links-to-files-of-other-repositories)).

Any other address answers `{"error": "nothing at GET PATH"}` with the status 404, the addresses of reviews before
1.0.0, `/r/REPO/N` and the addresses under it, among them.

NAME is the full name of the review or the thing, as `/issues/447-a-diff-of-1e5-lines-or-more-hangs-the-page`, or a
short form the command takes (see [How a review is named](#how-a-review-is-named) and [The commands of the state
repository](#the-commands-of-the-state-repository)): its id alone, `/issues/447` or `/reviews/12`, or its words
alone, `/issues/a-diff-of-1e5-lines-or-more-hangs-the-page`. When one fits, the
page shows it and puts its full name in the address, keeping the rest of the address. When an id or words fit
several, it says so in the command's words, as "issue 21 is the id of 21-a and 21-b; name the issue in full", with a
link to each and its title. When nothing fits, it says "No such issue" with the command's words, as "there is no
issue 9", and, when one name has the id or the words given, "It may mean NAME" with a link to it. When the name
could not be looked up at all, as while the server does not answer, the page says that the read failed, with the
reason and Try again, and looks it up again by itself once the server answers.

A review named by its branch is at `/reviews/PRODUCT:BRANCH`, its later rounds at `/reviews/PRODUCT:BRANCH:N`, the
name one part of the address: each slash of the branch is written `%2F` and the colons stand as they are, as
`/reviews/1-coduck:instances` and `/reviews/2-pond:feature%2Ffix-null-arrays:2`, with its threads at
`/reviews/2-pond:feature%2Ffix-null-arrays:2/thread/ID`. Its short forms are those the command takes: the branch
alone for its newest round, as `/reviews/instances`, and the branch and a round, as
`/reviews/feature%2Ffix-null-arrays:2`; `/reviews/feature/fix-null-arrays:2`, with the slash as it is, is no address.
The page shows the short form after the title and in the rows, as `instances` or `feature/fix-null-arrays:2`. In the
Reviews of an issue and of a project, where a title and the branch do not fit one line, the branch stands below
the title, which keeps the line, and is cut where it is wider than the row.

### Links to files of other repositories

In every Markdown text the page shows, of an issue, a project, a product, a comment, a review, a message, a note or
a Markdown file, a link whose address is a file on github.com, `https://github.com/OWNER/REPO/blob/REF/PATH`, with any
query and `#` part, keeps that address. A plain click on it opens CoDuck's view of the file in a new tab, at
`/linked?url=ADDRESS`; a click with a modifier key, a middle click and Copy link give the address on github.com
itself. Every other address, as the `tree` and `raw` addresses of github.com and one with a user, a password or a
port, stays an ordinary link. github.com is the one host whose addresses CoDuck reads and makes, of files here and
in `coduck link`, of issues and pull requests for `owner/repo#N`, and no setting names another.

CoDuck reads such a file from a clone on this machine that a review names, open or finished, one of whose remotes,
as its configuration holds them now, is that repository on github.com, compared as a product's origin is. The ref
is the longest run of the address's first segments that the clone holds: the tracking branch of that remote, then a
tag, then a local branch; `HEAD` is that remote's HEAD as the clone knows it, and a full commit id is that commit;
the rest is the path. When the ref is a branch with an open review of a product of that clone, the review a command
run in that clone takes (see [The registry of clones](#the-registry-of-clones)), the view goes on to that review's
file, at `/reviews/NAME/blob/PATH`. Otherwise it shows the file of the first such clone by path that holds it, read
only, naming the repository, the ref, the commit, the clone and its remote, with Open on github.com: a Markdown
file rendered, opening at the heading the address names, other text highlighted, a binary file as "Binary file, not
shown.", and a link by its target. A relative link inside a Markdown file shown there becomes the address on
github.com of its target at the same ref. When no clone a review names knows the repository, the view goes on to
github.com; when one knows it but holds no such ref, or no file at the path, the view says why, naming the clones.
A heading the file lacks and a line anchor as `#L10-L20` open the view at the top. Reading a linked file fetches
nothing and writes nothing, reads no clone that no review names, and names a remote by its name, never its URL.

The view says "Reading the file" while the server reads it, and reads it once, when it opens; a reload reads it
again. Its head names the path, and under it a line such as "github.com/OWNER/REPO, main, commit 9f1c2e4, from the
clone PATH, remote origin, read only", beside Open on github.com. When it cannot show the file it says why, in the
server's words where the server refused and in its own for an address that is none of a file on github.com, with
Open on github.com for an address of github.com and no link for anything else. When it goes
on, to a review's file or to github.com, it takes its own place in the browser's history, so Back returns to the
page that held the link. In the view, a plain click on a link to a file of github.com opens CoDuck's view of that
file in the same tab, an anchor alone goes to that heading of the file, a relative link that leaves the repository
is no link and is marked "outside the repo", and a runnable block cannot be run. The view has no keys of its own.
The previews of the editors, of a text, a message, a note, the description and a file, show such links as the text
will once it is saved, and a plain click there opens the view in a new tab and leaves what is typed as it was.

`coduck link` prints the address of a file to write in a text (see [Linking a file of a
repository](#linking-a-file-of-a-repository)).

### The width of a page, Zoom and Preview

The column of the pages of products, projects, issues and reviews, of their lists and of Problems, Held back and the
view of a linked file, the side column of an issue or a review within it, is 1240px wide up to a window of 1600px and
grows with a wider window up to 1680px; Home's grows from 1340px to 1780px. The inbox keeps its own width, and the
rendered view of a file in Files changed its column of 900px.

**Zoom**, in the head of the text of an issue, a product, a project's brief and a review's description, lays that one
text over the whole window, the page dimmed around it, with its threads, unfolded, and its editor while it is edited;
`z` does the same on the page of an issue, on a project's Brief and on a review's Overview. The editor of a file and of
a note, which are dialogs, have Zoom in their foot, which spreads the dialog across nearly the whole window. A second
press, Escape or a click beside a zoomed text ends it, one layer at a time as Escape goes, and so does leaving the text
or closing the dialog; an Escape on a zoomed dialog ends its zoom and leaves it open. While a text is zoomed the other
keys of a review rest, and a link to a place outside the text ends the zoom. A zoomed text stays under the reader
through a redraw, whatever grew or went above the block or the thread at its top, and keeps the focus, so that the
scroll keys reach it. When the zoom ends, the page under it is where it was and the text gives up the focus. A dialog of
running that opens over a zoomed editor gives the editor back zoomed when it closes. Zoom is the page's alone and kept
nowhere.

**Preview**, in the foot of every editor that shows its text beside a preview, hides the preview so that the Markdown
takes the editor's whole width, and a second press shows it again. It is the reader's choice for every editor, kept in
the browser's local storage as `coduck.preview`. The editor that mends a description whose save met another change has
no Preview and keeps its preview, which shows the two sides of each conflict. Neither Zoom nor Preview changes what an
editor saves. While the preview is hidden, a block run from the text shows its progress only once Preview is pressed
again; the output it writes into the text comes as ever.

A table of rendered Markdown is as wide as its cells need, up to its column, and scrolls sideways beyond it, keeping its
place through a redraw. A cell breaks no word, in code and in a link neither, so a narrow column never breaks a short
one, and a table with a long path or address scrolls. A table that holds a thread on one of its rows, in the rendered
view of a file or in the description, is at least as wide as its column, and the thread is as wide as the column and
stays in view while the table scrolls.

### Help and keys

A question mark beside a heading, a count or a control says what it means: its words show while the pointer is over
it or the keyboard's focus is on it, and a click keeps them until a second click, a click elsewhere or Escape.

`?`, typed anywhere but in a field while no dialog or large diagram is open, and Keyboard shortcuts in the
settings menu open the dialog "Keyboard shortcuts": the keys of the page shown first, then those of every page,
then those of the other pages. In a field, `?` is typed as it is.

A key of a page acts while no field has the keyboard's focus and nothing stands over the page: a dialog, the large
diagram, a menu, picker or panel that a control opened over the page, or the settings menu. On a review the list of
commits that the head opens is no such menu: a key acts while it is open, and a key that shows the other tab closes it.
On the pages of products, projects and issues the checkbox of a row is no field, and `?` opens the shortcuts from it
too. There, a key held down repeats only to move, `j`, `k` and the arrows, and every other key acts once for each press;
`Enter` on a focused button, link, checkbox or field is that control's own, so that the row of the mark opens only while
no control has the focus. On a review a key held down repeats, but `v` and `z`, which act once for each press; on the
review list the keys act as they always did.

- **Every page**: `?`, the keyboard shortcuts; `Escape` closes what is on top, one at a time: the words of a question
  mark, a menu, the search's list, a dialog, the settings menu, a zoom. A menu closed so gives the focus back to the
  control that opened it.
- **A field, while the list of issues that `#` opened is shown** (see Linking an issue under [Comments on issues and
  projects](#comments-on-issues-and-projects)): the focus stays in the field; the arrows down and up, the next and the
  previous issue; `Enter` or `Tab`, put the issue marked in as a link; `Escape`, close the list alone, so that the
  dialog, the editor or the panel around the field stays open. Every other key types and narrows the list. A key
  with Ctrl, Cmd or Alt is the field's own and closes the list, so Ctrl or Cmd with `Enter` still posts or saves what
  you typed, and keys typed while an input method composes are the input method's.
- **The review list**: `j` and `k`, the next and the previous row; `Enter`, open the review marked; `/`, the search
  field.
- **A review**:
  - `o` and `f`: show Overview or Files changed from its top, as a click on its tab does; on the tab shown already
    the key does nothing.
  - `n` and `p`: the next and the previous change, on the Files changed tab, which they open from Overview.
  - `j` and `k`: the next and the previous thread that is not resolved, drafted threads included, on the Overview
    and Files changed tabs.
  - `]` and `[`: the next and the previous file, on the Files changed tab, which they open from Overview: the column
    scrolls the file's bar up to its top, as a click in the file tree does, and a folded file stays folded.
  - `n`, `p`, `j` and `k` step through what the cards show, so they pass over the changes and threads of a folded
    file, a file marked viewed among them; `]` and `[` stop at its bar.
  - `v`: mark the file in view viewed, or unmark it, as its Viewed does.
  - `z`: on Overview, Zoom of the description, or back.
  - `Esc`: close a dialog or a menu.
  - Ctrl or Cmd with `Enter`: submit the comment being typed.
  - `Shift` with `Enter` in the text of a comment being written: run the runnable block the caret is in; elsewhere
    in the text it makes a line break, as it always did. See [Running a block in the
    page](#running-a-block-in-the-page).
- **Issues**: `j` and `k`, the next and the previous row; `x`, check or uncheck the row marked; `Enter`, open the
  issue marked; `/`, the search field; `n`, New issue.
- **The inbox**: `j` and `k`, or the arrows down and up, the next and the previous issue; `x`, check or uncheck the
  issue shown; `a`, accept; `c`, cancel; `l`, add a label; `L`, with Shift, take one of its labels away; `p`, add it
  to a project; `m`, add it to an issue, as a child; `o`, open the issue; `u`, undo the last triage; `/`, the filter
  field, which Enter or Escape leaves; `n`, report an issue. While issues are checked, `a`, `c`, `l`, `L`, `p` and
  `m` act on them, and `Escape` lets them go.
- **Projects**: `j` and `k`, the next and the previous row; `Enter`, open the project marked; `p`, pin it or take
  its pin away; `/`, the search field; `n`, New project.
- **A project**: `1`, `2` and `3`, the tabs Board, Brief and Reviews; on the board `j` and `k`, the next and the
  previous row or card; `x`, check or uncheck it; `Enter`, open the issue marked; `s`, its state menu; `a`, accept it
  when it is proposed; Left and Right, fold and unfold its children, Left on a child going to its parent; `Shift+J`
  and `Shift+K`, In order, move it down or up in its list; `n`, Add issue; `v`, the other layout; on Brief, `z`,
  Zoom of the brief, or back.
- **An issue**: `z`, Zoom of the text, or back.
- Products, a product and Problems have no keys of their own.

## The command

Every command names a thing first and what it does to it second, `coduck THING VERB`, as `coduck review show` and
`coduck issue reply`. The things are `review`, `issue`, `project`, `product`, `server` and `state`, each a section
below in that order, and the same action has the same verb on every thing that has it: `new`, `list`, `show`,
`text`, `set`, `unset`, `add`, `remove`, `move`, `attach`, `comments`, `comment`, `reply`, `resolve`, `reopen` and
`wait`. Two commands run git and then do what CoDuck adds, `worktree add` and `clone` (see [Starting from a worktree
or a clone](#starting-from-a-worktree-or-a-clone)), eight cut across things, `watch`, `held`, `link`, `changes`,
`skill`, `docs`, `version` and `upgrade` (see [Across things](#across-things)), and two groups work with a program beside
CoDuck and are named after it, `gh` and `herdr` (see [Integrations](#integrations)).
`coduck -h` lists the commands in these four groups, `coduck THING -h` the verbs of a thing in the order of its
section below, and `coduck THING` with no verb prints that help on standard error and exits 2. What a command does
is chosen by its words, never by an option: an option filters what is read, chooses JSON, names something or marks
one message.

Run a command of a review in a worktree of a clone. It takes the open review of the branch that is checked out, of
the clone's product, whichever clone of it the command runs in (see [The registry of
clones](#the-registry-of-clones)), or the review that `-r REVIEW` names, from any folder (see [How a review is
named](#how-a-review-is-named)). The products of a clone are those the registry of clones names it for, or, where it
names none, those whose origin is one of its remotes; where none of them has an open review of the branch, the
command takes the one open review of a branch of that name, of any product, whose recorded head the clone holds, as
after the review's product changed. Without `-r`, a branch with no open review is refused, as `branch split-height
has no open review of product 3-coduck`, and so are a detached `HEAD`, a clone that fits no product, as `this clone
fits no product, so its branch split-height names no review here; name the review with -r REVIEW, or the clone's
product once with coduck product register PRODUCT`, and a branch with an open review in each of two products of the
clone, which names both.

`coduck -C DIR THING VERB` runs any command as if CoDuck was started in DIR: the clone, the worktree and every FILE
that is not absolute are found from DIR, and a DIR that is no folder is refused. `coduck -n NAME THING VERB` runs any
command under NAME, see [Names](#names). `-n` and `-C` stand before the thing, `-r REVIEW` after the verb, and the
issue, project or product a command works on first after the verb:
`coduck -n docs-session review show -r split-height -u`, `coduck issue show 448`. Where a command reads text from
FILE, `-` reads standard input. There are no long options: help is `-h`, on `coduck`, on every thing and on every
command. A refused command prints the reason on standard error and exits 1; a usage error exits 2. A word that is no
command exits 2 with `coduck: WORD is no command; coduck -h lists them`, and a word that is no verb of its thing
with `coduck: WORD is no verb of THING; coduck THING -h lists them`; where a command of that place is much like the
word, more than 0.8 alike by Python's `difflib`, the line names the likest between its two halves, as
`coduck: issues is no command, did you mean issue? coduck -h lists them`, and no other word is guessed. Every
command that writes to a review says in its output which review, by its name, and every command that prints a thing
or a list takes `-j`, for JSON. The commands of issues,
projects and products need no repo and take no `-r`; see [The commands of the state
repository](#the-commands-of-the-state-repository). Neither does `watch`, which prints the changes of issues,
projects and reviews as they happen; see [Watching issues, projects and
reviews](#watching-issues-projects-and-reviews).

### How a review is named

A review is named by its product, its branch and its round: the first review of a branch is `PRODUCT:BRANCH`, as
`1-coduck:split-height`, and every later one `PRODUCT:BRANCH:N`, with N from 2, as `1-coduck:split-height:2`. PRODUCT
is the product's full name and BRANCH the branch's name exactly as git holds it, with its slashes, capitals, dots and
underscores, as `2-pond:feature/fix-null-arrays`; git takes no colon in a branch's name, so the first colon ends the
product. The first round is never written with `:1`. A new review of a branch takes one more than the highest round
of the reviews of that product and branch named so, or the first; while a review of that product and branch is open,
an open is refused, as `branch split-height has an open review already: review 1-coduck:split-height`, whichever
clone opened it, and so is a second open at the same moment. The ref of a review is
`refs/coduck/branches/PRODUCT/BRANCH/@N`, each component of the branch a folder, each `@` in it written `@@`, and the
round last, `@1` for the first; a branch git can keep is one CoDuck can review, and an open of a branch whose ref git
cannot write is refused in git's words. The name never changes; the title can.

A review opened before 1.5.0 keeps its name, an id and the words of the title it opened with, as
`12-keep-the-split-as-tall-as-its-column`, and its ref `refs/coduck/reviews/NAME`; no new review is named so.

`-r REVIEW`, and an address of the page, name a review: in full (`-r 1-coduck:split-height`, where `:1` names the
first round too), by its branch alone (`-r split-height`, the newest round of that branch in the one product that has
reviews of it), by its branch and its round (`-r split-height:2`, and `split-height:1` for the first), and a review of
before 1.5.0 by its id (`-r 12`) or by its words (`-r keep-the-split-as-tall-as-its-column`): the full name first,
then the id, then the words, then the branch, and the first that fits anything decides. When an id, words or a branch
fit several reviews, the command refuses and names them, as `review 7 is the id of 7-a and 7-b; name the review in
full`, or, for a branch that two products have reviews of, `review split-height names a review of the branch
split-height in 2 products, 1-coduck:split-height and 2-pond:split-height; name the review in full`; when nothing
fits, it says `there is no review X: a review is named in full, by its branch, or by its branch and round, and one
opened before 1.5.0 by its id or by its words, as coduck review list prints them`. In an address of the page and of
the server a name is one segment, each slash in it written `%2F`.

A review that a version before 1.0.0 kept in its clone, named `REPO/N`, came into the state repository with the id of
the letters of its repo's name, small and with every character outside a to z left out, or `r` when none is left,
followed by its number, and the words of the title it opened with: `coduck/4` became `coduck4-` and those words, and
`example-tool/2` became `exampletool2-` and its words. Such ids never count toward the id of a new review. `REPO/N`
names no review.

### Names

`-n NAME`, before the thing like `-C`, gives the name the command writes under: the author of every event it adds and
of the commit on the review's ref, and the review's author when it opens one. With `-w`, `review reply` and
`review comment` write under the reviewer's name instead and record NAME as the name they were posted through (see
[Posting for the reviewer](#posting-for-the-reviewer)). NAME is also the caller's name, for `review wait` and
`review show -u`, and for `wait` and `show -u` on the comments of an issue or a project, which count what NAME wrote
or posted as the caller's own and what any other name wrote as news, and for `watch`, which leaves out what NAME
wrote or posted. Without `-n` the name is the setting `coduck.cliuser`. NAME follows the rule of every name (see
[Settings](#settings)) and must differ from the reviewer's name, ignoring case; both refusals exit 1 before anything
is written. Every command that reads names checks NAME, also one that writes nothing, such as `review show`; `skill`,
`docs`, `version`, `review list`, `state migrate`, `state remote`, `gh pr link`, `gh pr watch` and the commands of
`herdr marks` leave it unread.

Every command reads both names, `coduck.cliuser` and the reviewer's, from git's configuration in the state
repository: the machine's, the user's and the state repository's own, never the clone or the folder it runs in;
before the state repository exists, from the machine's and the user's alone. A change writes under NAME and compares
it with the reviewer's name there. A command of products, projects and issues that writes nothing, a `list`,
`inbox`, `comments`, or `show` without `-u`, and `state problems`, leaves `-n` unread; `show -u`, `wait` and `watch`
read it as the caller's name, and refuse the reviewer's.

Give each session its own name, the one under which the reviewer and other sessions find it, and use it on every
command of a review:

```sh
coduck -n docs-session review show -u
coduck -n docs-session review wait -s <version>
```

Whatever the name, a command writes on the author's side and the page on the reviewer's; the one exception is a
message that a command posts for the reviewer with `-w`, which is on the reviewer's side. The review records the
side of every write: what is new for the reviewer, the ready signal and the icon of a message, the robot or the
reviewer's initial, read that side.
Two sessions under two names can work on one review, and each one's writes, notes left out, are news for the other.

### `coduck review`

`coduck review` opens a review of a branch, reads it, answers in it and changes it. Its verbs, in the order
`coduck review -h` lists them, are `new`, `list`, `show`, `comments`, `text`, `set`, `add`, `remove`, `attach`,
`comment`, `reply`, `resolve`, `reopen`, `wait`, `note add`, `note edit`, `note remove`, `pull`, `head`, `ready` and
`done`; each but `new` and `list` takes `-r REVIEW`.

#### Opening and describing

- `coduck review new [-b BASE] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] [FILE]` opens a review of the current
  branch in the state repository, with FILE as its description, and puts the clone it runs in in the [registry of
  clones](#the-registry-of-clones) of the product. Without FILE the description is empty and the title is the
  branch's name until `review text` gives one; with FILE the title is the first line of the description that is not
  empty, without its leading `#` marks, and a FILE without one is refused. Keep the title to a few words that name
  the change, at most 60 characters: a longer one is not refused, but the page cuts it in the review bar. Without
  `-b` the base is the branch that origin's `HEAD` names, else `main`, else `master`. BASE is a local branch
  (`-b feature-x`) or a remote tracking branch (`-b origin/main`), by its short name or its full ref, recorded by the
  branch's name, `feature-x` and `main`, and for a remote tracking branch with the address of its remote too; one of
  a remote that has no address is refused. The review is named by its product, its branch and its round (see [How a
  review is named](#how-a-review-is-named)). A branch with an open review already, whichever clone opened it, a
  branch with no commits, the base itself and a detached `HEAD` are refused, the first as `branch split-height has an
  open review already: review 3-coduck:split-height`.
- **The product** is the one `-p PRODUCT` names, in full, by its id or by its words, whatever the remotes say; the
  registry then keeps it for the clone, so that the next review there needs no `-p`. Without `-p` it is the product
  the registry names for the clone, or where it names several, the one of them whose origin is a remote of the clone;
  where it names none, the one product whose origin is a remote of the clone, compared by the host and the path of
  their addresses as [What a URL must be](#the-remote-of-the-state-repository) says, and the review records that
  remote's URL as how the product was found. Where no product fits, `review new` refuses with `no product fits this
  clone: ...` and the command that would make one from the clone, `coduck product new -o URL -t TITLE`; where
  several do, it names them, as `1-x and 2-y both have an origin that is a remote of this clone; name the product
  with -p`. `review new` never makes a product.
- `-l LABEL` gives the review a label, once per label; a label is any one line, whether or not the product offers
  it, and a backport is a label. `-i PROJECT` names the review at the end of the project's `reviews`, and `-c ISSUE`
  at the end of the issue's, once per project or issue, each named as the commands of the state repository name
  them, in the same step that makes the review.
- It prints the review's name, its branch and its product, then what names it: `opened review
  3-coduck:split-height of split-height for product 3-coduck, in project 4-the-split-view, a part of issue
  9-split-height`.
- `coduck review text [-r REVIEW] FILE` replaces the description, and with it the title; the name stays, and it
  prints `text: review NAME`. The reviewer can edit the description too, so read it with `review show` first.
- `coduck review set [-r REVIEW] base BASE` changes the base, records it by the branch's name as `review new` records
  it, with the merge base of the recorded head and that base, and prints `review NAME is against BASE`, as `review
  3-coduck:split-height is against main`. The change shows in the conversation. It is made over the recorded span and
  the base, and refused where another write changed them meanwhile: "the base or the recorded head of review NAME
  changed meanwhile; change the base again".

#### Product and labels

- `coduck review set [-r REVIEW] product PRODUCT` gives a review opened before 1.5.0 another product, named in full,
  by its id or by its words, and prints `product of review NAME: PRODUCT`; a review named by its product and branch
  keeps its product and refuses: `review NAME is named by its product, which it keeps; open a review of the branch
  for the other product`.
- `coduck review add [-r REVIEW] labels LABEL ...` adds labels at the end of the review's labels, and
  `coduck review remove [-r REVIEW] labels LABEL ...` takes them out; each prints the labels after it, as `labels of
  review NAME: page, backport`, or `none`. A label the review holds already is not added again, and one it does not
  hold is refused when it is to be taken out.
- A change of the product or of the labels is one commit, with an event in the conversation, `NAME changed the
  product from P to Q at TIME` and `NAME added the labels a, b at TIME` or `took out the labels`; neither changes the
  state of the review, is new for the reviewer or wakes a waiting caller, and a finished review takes them as an
  open one does.

Which projects and issues name a review is in their files, never in the review:
`coduck project add PROJECT reviews REVIEW`, `coduck issue add ISSUE reviews REVIEW` and `remove` in place of `add`
change it, as `review new -i` and `-c` do (see [The commands of the state
repository](#the-commands-of-the-state-repository)).

#### Reading and waiting

- `coduck review show [-r REVIEW] [-u] [-j]` prints the head of the review, the description, the notes with their
  ids, oldest first, every thread and the pending edits, and last the line `version: <id>`. The head is these lines,
  the labels, the projects and the address of before only where they say something:

  ```text
  Keep the split as tall as its column
  3-coduck:split-height, product 3-coduck (CoDuck), opened by split-session at 2026-12-04T10:00:00+00:00
  split-height into main, open, needs-input
  clone /home/ada/src/coduck/.git
  labels: page, backport
  projects: 4-the-split-view, 6-the-page (through issue 9-split-height)
  formerly coduck/4
  head <commit>, merge base <commit>
  ```

  The title; the name, the product with its title, or `no such product` where its file is gone, and who opened the
  review when; the branch into the base, the state and, while it is open, `needs-input`, `approved` or `ready`
  (`status` in its JSON); the clone this machine reads its code in, as `clone PATH`, or `no clone on this machine`;
  the labels; every project the review belongs to, one that holds it only through an issue followed by that issue;
  the address of before of a review made before 1.0.0; and the head and merge base it compares, and, where the head
  here is not the head the review recorded, the line `recorded head <commit>, merge base <commit>; the head here is
  ahead of it` (or `is behind it`, `has diverged from it`, `cannot be compared with it here`), or `no head
  recorded`. A note's
  first line is `note <id> by NAME at TIME`, with `, changed by NAME at TIME` once it was changed, and its Markdown
  follows, indented. A message that a session posted for the reviewer shows its author as
  `REVIEWER (through NAME)`, NAME being that session. The conversation shows the ready signal as
  `NAME gave the ready signal at TIME` and the mark needs input as `NAME marked the review as needing input at
  TIME`. With `-u` it prints only what waits on the caller, the name
  `-n` gives or else `coduck.cliuser`: the open threads whose last word is another name's, and the pending edits;
  a message the caller posted for the reviewer is the caller's own word. It also lists a resolved thread whose last
  message is another name's and came after the caller's last write to the review, any commit under the caller's
  name, so that an answer that came while no `review wait` ran is not missed; its first line ends with `, shown for
  the answer after your last write`, it carries `"answered": true` with `-j`, and once the caller writes anything to
  the review it is no longer listed. A caller who never wrote to the review is shown no resolved thread. Each
  thread's first line says where its lines are now, as `now lines 23 to 24`, or that it is outdated, with its place
  when it has one, as `outdated, placed at line 18`. A thread on a file as a whole is headed `thread ID on PATH as a
  whole, open`, with `, deleted by the branch` when it is on a file the branch deletes and `, outdated` when it is,
  and its opening says `on PATH as a whole at COMMIT:` with no lines under it. The conversation shows a change of
  the product as `NAME changed the product from P to Q at TIME` and of the labels as `NAME added the labels a, b at
  TIME`, `NAME took out the labels c at TIME`, or both joined by `and`. With `-j` it prints JSON: `review` is the
  record, beside it stand `name`, `product` with its `name` and `title`, `labels`, `projects`, every project the
  review belongs to, `through`, those it belongs to through an issue with the issues, `partOf`, the issues and
  projects that name it, `clone`, the clone this machine reads its code in, with its `path`, null where this machine
  has none, `recorded`, the head and merge base the review recorded, and `relation`, how the head here stands to it,
  and for a review made before 1.0.0 `formerly`; each
  thread has `position`, where its lines are while it is current, `{}` for a current thread on a file as a whole, and
  `place`, where it sits, the two equal for a current thread on lines; an event that a session posted for the reviewer
  has `through`, `notes` holds the notes and `specs` the run specifications.
- `coduck review comments [-r REVIEW] [-j]` prints the threads of the review alone, each as `review show` prints it,
  with the conversation among them, and nothing of the description, the notes or the pending edits; its last line is
  the version, as that of `review show`, and `-j` prints the threads as `review show -j` holds them.
- `coduck review wait [-r REVIEW] [-s VERSION] [-t SECONDS]` returns as soon as a name other than the caller's has
  written to the review after VERSION (a message, a verdict, a resolve or reopen, an edit or its withdrawal, a new
  description, a change of base, the ready signal), or anyone has marked it done, the caller included, since two
  sessions can share a name. A message that a session posted for the reviewer was written by that session's name:
  it is news for every other name and none for that session. A note, a run specification, a change of the product or
  the labels, a head or a remote the review records, and a migration are no news. It prints what arrived and the new
  version and exits 0.
  Without `-t` it has no time limit; with `-t`, after SECONDS it prints `no news on review NAME since <id>` and
  exits 1. VERSION is the full id of one of the review's versions, as `review show` prints it; a version from before
  a migration counts too, since the migration adds its commit after it. Without `-s`, it counts from the caller's
  own last change, or from the opening when the caller made none. It never reads standard input, so it can run in
  the background. It reads the state repository alone, so a clone that moves meanwhile ends no wait. It sees a
  change that CoDuck made within a quarter of a second, by the signal of a change (see [Where things are
  kept](#where-things-are-kept)), and one made by hand within two seconds; at its time limit it reads once more, so
  that what came meanwhile is never answered as no news. A failure of git ends it with git's own message.
- `coduck review list [-j] [-a] [-p PRODUCT]` prints the open reviews, and with `-a` the finished ones too, by id,
  one line each with the review's name, its state (`needs-input`, `approved` or `ready`, or how a finished one
  finished), its product, its branch into its base, its first project by the order of names and its title, a column
  that no row fills left out; then, for each review ref this version cannot read, `NAME: REASON`. `-p PRODUCT` keeps
  the reviews of one product, and leaves out the refs that cannot be read. `-j` prints the entries those filters keep
  as the server answers them, `{"reviews": [...]}` (see [The HTTP API](#the-http-api)). It reads no name.

The author's loop is `coduck -n NAME review show -u`, act on each item, then `coduck -n NAME review wait -s` with
the version that `review show` printed, under the same NAME throughout. Counting from that version means nothing
that arrived in between is missed, from the reviewer or from another session under another name.

#### Answering

- `coduck review reply [-r REVIEW] [-w] [-i] THREAD FILE` adds a message to a thread; THREAD is a thread id or
  `conversation`. It prints `reply: review NAME, thread ID`.
- `coduck review comment [-r REVIEW] [-w] [-i] PATH[:N[-M]] [old] FILE` starts a thread and prints `comment: review
  NAME, thread ID`: on lines N to M of a file at the head of the branch, or with the word `old` on the lines of the
  merge base; or, with PATH alone, on the file as a whole, a file of the head, changed or not, or with `old` a file
  the branch deletes. A PATH whose part after its last colon is digits, or digits, a hyphen and digits, is read as a
  path with lines. A file as a whole that is not there is refused: `the head has no file PATH; for a file the branch
  deletes, put old before FILE`, and with `old`, `the merge base has no file PATH, or the head still holds it: old
  takes a file the branch deletes`.
- `-i`, on either, posts the message with the mark needs input, also together with `-w`: on an approved or ready
  review it ends the approval and the ready signal; see [The state of a review](#the-state-of-a-review). It is
  taken on any open review and refused, with exit 1 and nothing written, on a finished one.
- `coduck review resolve [-r REVIEW] THREAD` and `coduck review reopen [-r REVIEW] THREAD` print `resolve: review
  NAME` and `reopen: review NAME`.

#### Posting for the reviewer

With `-w`, `review reply` and `review comment` post the message for the reviewer, as when the reviewer worked out an
answer with a session and asked it to post the outcome. The message is the reviewer's: its events and its commit
are written under the reviewer's name, the setting `coduck.webuser` or else `user.name` as git gives them for the
state repository when the command runs, on the reviewer's side, and both also record the name the command runs
under, the one `-n` gives or else `coduck.cliuser`: each event as `through`, and the commit in a trailer `Through`.
A new thread records it on its opening as well as on its message. A `Through` trailer counts only beside `Role:
reviewer`.

It is the reviewer's word: with `-i` it carries the mark needs input on the reviewer's side, recorded with the
same `through`, and ends an approval as the reviewer's own mark does; the page shows it under the reviewer's name,
and it answers what the author's side wrote before it, so that those messages are no longer [new
for the reviewer](#what-is-new-for-you). It is no look at the review: commits, a new description or base and the
ready signal that were new for the reviewer stay new, and a review the reviewer has not written in themselves stays
not reviewed yet. For `review wait` and `review show -u` it is the posting session's own: it is news for every other
name and none for that session, and a thread whose last word it is waits on every other name and not on that
session. Two sessions under one name take each other's writes for their own, so a session that posts for the
reviewer runs under a name of its own, never under the name of a session that waits on the review: that session
would not wake.

Only a message can be posted for the reviewer: `-w` exists on the verbs `reply` and `comment` and on no other, so a
session cannot approve, resolve, reopen, describe, change the base, the product or the labels, add a note, give the
ready signal or mark a review done for the reviewer. `-w` is refused, and exits 1 before anything is written, where
git gives the state repository neither `coduck.webuser` nor `user.name`, as the server is; and a name from `-n` that
is the reviewer's is refused with `-w` as without it. The page never posts through a name, so a draft carries none.

#### Taking in edits

`coduck review pull [-r REVIEW]` applies the pending edits to the worktree and its index, in the order they were
made, marks them taken, and commits nothing. Commit what it applied at once; only the commit puts the change on the
branch. The convention is a commit message that starts with the editor's name in square brackets.

Pull runs in a worktree of a clone of the review's product that has the review's branch checked out, so with `-r REVIEW`
from another folder, point it at that worktree with `-C`; anywhere else, a folder in no repo and a worktree of another
repo included, it is refused and says where it runs. Before the edit's change it writes the old text of the file into
the clone's objects, so that git's three way merge finds it. It needs no uncommitted change to a tracked file, and no
merge, cherry pick, revert or rebase in progress. It prints one line per edit and exits 0 when every edit was taken, 1
otherwise:

- An edit that clashes with the branch leaves git's conflict markers in the file, counts as taken and ends the
  pull. Resolve the markers, commit, and pull again for the edits after it.
- An edit that git cannot apply at all stays pending, and pull says why.
- An edit can add or remove a file, and pull stages it as such.
- An edit that the reviewer replaced with a later edit of the same file is withdrawn, and pull does not apply it.
  The line of the later edit names the edits it replaced, oldest first, also those that they had replaced in turn:
  `took edit C of PATH by NAME into the worktree and its index; it replaces edits A and B`, or `edit A` for one.
  The line of such an edit that clashes ends the same way.
- An edit that the reviewer withdraws while pull applies it stays in the worktree; pull says so and exits 1. Undo
  that change before you commit, if the withdrawal stands.
- A pull that stops halfway leaves its edit staged and still pending. Commit it and pull again to mark it taken,
  or discard it and pull again to apply it again.
- With no pending edits, pull says so and exits 0.

An edit still pending when the review is marked done is never taken in.

#### Saying it is ready

`coduck review ready [-r REVIEW] [-o REMOTE]` gives the ready signal on an approved review: nothing more is in flight,
and the approved commit is at a remote. It writes a `ready` event in the conversation, in one commit named `ready`, and
prints `review NAME is ready`. It is given on a review that is approved, as [The state of a
review](#the-state-of-a-review) has it, and whose approved commit, the head the approval saw, a remote branch of the
clone it reads the code in holds, `refs/remotes/REMOTE/BRANCH` as your last push or fetch left it: CoDuck never pushes
or fetches, so push the branch first; a plain `git push REMOTE BRANCH`, which sets no upstream, is enough. The remote it
checks is the one `-o` names; else the one the review names, a remote of the clone that is the repository of the URL the
review records; else the branch's upstream, where that is the branch of its own name on a remote; else the one remote
whose branch of that name holds the approved commit. Where the review named none, or `-o` names another, the review
names the remote it checked from then on, by its URL, in a commit `remote` just before the `ready`. It is refused, with
exit 1, on any other review, so also after a message with the mark needs input until the reviewer approves again, and
with `push the branch first: ...` where the remote branch lacks the approved commit, or names the remotes when two hold
it and asks for `-o`; where the URL the review names, or the branch's upstream given as a URL, is no remote of the
clone, it says so and asks for a remote of it or `-o`; a refused ready records no remote. As every write of the author's
side, it records first a head the branch moved to, which ends the approval and stays when the ready is then refused. On
a review that is ready already it writes nothing and exits 0, but with `-o` it records that remote where its branch
holds the approved commit. It is news for the reviewer and ends nothing. After it, another head recorded for the branch,
a new description or base, or a message with the mark needs input takes the review back to needs input; a message
without the mark, by either side, leaves it ready.

#### Recording the head

`coduck review head [-r REVIEW]` records the head of the review's branch, as the clone it reads the code in has it,
as the head the review recorded, with its merge base, and prints `review NAME records head <commit>`. The server
records a branch that moved ahead within seconds, and your next write records a rebased one; a branch reset to an
earlier commit is recorded by `review head` alone, which records whatever the branch holds. On the recorded head it
writes nothing and prints `review NAME has head <commit> recorded already`; it is refused on a finished review, and
where the recorded head or the base moved meanwhile, on another machine. It is news for no one, and ends an approval
as every other head the review records does.

#### Notes

- `coduck review note add [-r REVIEW] FILE` adds a note, the Markdown of FILE, and prints `added note ID to review
  NAME`.
- `coduck review note edit [-r REVIEW] ID FILE` changes note ID to the Markdown of FILE, and prints `changed note ID
  of review NAME`.
- `coduck review note remove [-r REVIEW] ID` removes note ID, and prints `removed note ID from review NAME`.

A note that holds only white space or more than 10,000 characters is refused, and so is an ID the review has no note
under; each exits 1. Each write is one commit named `note`. See [Notes](#notes) for what a note is.

#### Finishing

`coduck review done [-r REVIEW]` ends the review and prints `review NAME is done`. It does what the Done button does,
and takes no note. As every write of the author's side, it records first a head the branch moved to; the review then
keeps the span it recorded as the span it covered.

#### Attaching a file

`coduck review attach [-r REVIEW] FILE`, `coduck issue attach ISSUE FILE`, `coduck project attach PROJECT FILE` and
`coduck product attach PRODUCT FILE` attach FILE to that review, issue, project or product, the review named as `-r`
names one and the others in full, by their id or by their words. Each writes under the name `-n` gives, or else
`coduck.cliuser`, on the agent's side, and takes no other option. It prints one line, the Markdown that puts the
file into a text: `![FILE](/assets/FOLDER/NAME/FILE)` for a `.png`, `.jpg`, `.jpeg`, `.gif` or `.webp` file,
`[FILE](/assets/FOLDER/NAME/FILE)` for every other, and the same line when the thing's folder holds those bytes
already and nothing is written. See [Attached files](#attached-files) for the names and the limit.

```sh
$ coduck issue attach 12 "Screenshot 2026-12-04 at 10.15.32.png"
![screenshot-2026-12-04-at-10.15.32.png](/assets/issues/12-the-board-forgets-its-filter/screenshot-2026-12-04-at-10.15.32.png)
$ coduck -n board-session review attach -r 7 flame.svg
[flame.svg](/assets/reviews/7-faster-board/flame.svg)
$ coduck issue attach 12 dump.parquet
coduck: a file attached holds at most 5,242,880 bytes (5 MB), and dump.parquet holds 9,437,184
```

It reads the size of FILE before it reads its bytes, and reads at most one byte past the limit. It exits 0 with
the line, 1 with `coduck: WORDS` on standard error for a file that is empty or too large, a name that names no
thing, a FILE it cannot read and a state repository it cannot write, and 2 for a wrong use.

### `coduck issue`

`coduck issue` reports, reads and changes the issues of the state repository, and the comments on them. Like the
commands of projects and products below, its verbs run in any folder, need no repo and take no `-r`; how they name a
thing, what every change prints and what a FILE may hold is under [The commands of the state
repository](#the-commands-of-the-state-repository).

- `coduck issue list [-j] [-p PRODUCT] [-s STATE] [-l LABEL] [-a]` lists the open issues, one line each: the name,
  the state, followed by `, blocked` while an issue that blocks it is open, the product, `no product` where it names
  none, and the title; by the order of the seven states, each newest first, then by name, and those that cannot be
  read last, as `unreadable`. `-p` once per product, `-s` once per state and `-l` once per label narrow the list, and
  an issue needs every label. `-a` lists closed issues too, and `-s` lists the states it names, closed or open.
- `coduck issue inbox [-j] [-p PRODUCT]` lists the inbox, across products.
- `coduck issue show [-u] [-j] ISSUE` shows an issue: its product, its state, its labels, its assignees, its
  milestone, what it is a part of, its children as a board, what blocks it, what it blocks, its pull requests, its
  twin and its reviews, each review with its state or `not here`, its other fields, who made it and who changed it
  last, its problems and its text, and last `version: <id>`. A line is printed only for what holds a value, as
  `assignees: ada, grace hopper`, `milestone: 1.8.0` and `twin: owner/repo#12`. With `-u` it prints, in its place,
  what waits on the caller in the comments on the issue, as below.
- `coduck issue new [-p PRODUCT] [-s STATE] [-l LABEL] [-i PROJECT] [-c ISSUE] (-t TITLE [FILE] | FILE)` reports or
  writes an issue and prints `created issue 447-a-diff-of-1e5-lines-or-more-hangs-the-page, inbox`. A reported issue
  goes to the inbox. One made with `-i`, an issue of PROJECT at the end of its board, once per project, or with `-c`, a
  part of ISSUE at the end of its children, once per issue, is proposed, and the one commit that makes it changes those
  files too. `-s` gives another state, any of the seven. Without `-p` the product is that of the first project or parent
  whose product exists.
- `coduck issue set ISSUE FIELD VALUE ...` changes the `title`, the `state`, the `product` or the `twin`, the issue
  on GitHub that the issue is paired with, as `OWNER/NAME#N` with N of 1 or more, and prints the value, as
  `twin of issue 448-keep-the-anchor: owner/repo#12`; `coduck issue unset ISSUE twin` empties the twin, and prints
  `twin of issue 448-keep-the-anchor: none`. No command sets the `milestone`, which is written by hand or by the
  GitHub sync, and `unset` takes no other field than the twin; the page on an issue says where it is written by
  hand, under [Twin, assignees and milestone](issue.md#twin-assignees-and-milestone).
- `coduck issue add [-b ITEM] ISSUE FIELD ITEM ...` adds `labels`, `assignees`, `children`, `blocked-by`,
  `pull-requests` or `reviews`, with `-b` among `children` or `reviews`; `coduck issue remove ISSUE FIELD ITEM ...`
  takes them out, and `coduck issue move [-b ITEM] ISSUE FIELD ITEM` moves a child or a review. Each prints the
  whole list.
- `coduck issue text ISSUE FILE` replaces the text below the title.
- `coduck issue attach ISSUE FILE` attaches a file, as under [Attaching a file](#attaching-a-file).

**Comments.** These verbs work under `coduck issue` with ISSUE, as below, and the same under `coduck project` with
PROJECT. THREAD is a thread's id, eight hex digits, and FILE the message, in Markdown. See [How comments are
kept](#how-comments-are-kept) for what they write.

- `coduck issue comments [-j] ISSUE` prints `issue NAME: TITLE`, then each thread in the order of the ids, with no
  blank line between them, and last `version: <id>`, the version of the comments ref, the action id of its newest
  commit or that commit's id where it carries none, or `version: none` before the first comment. A thread's first
  line says where it is and its state, as `thread 5be07d21 on the issue, open`, `thread 0c9a4e17 on lines 7 to 8,
  open, now lines 9 to 10`, or for a thread whose lines changed `..., outdated` and `..., outdated, placed at line
  9`; its events follow as `review show` prints a review's. The mirrored thread of an issue says so after where it
  is, as `thread 5be07d21 on the issue, mirrored, open`; its messages come in the order of their times, and the
  line `NAME marked it as mirrored at TIME` stands where the log holds it. A message shows the text it has now. An
  edit of a message stands where the log holds it and names its message as the line of that message does, by the
  name and the time it was written under: `NAME edited the message of AUTHOR at WRITTEN at TIME, which said:` with
  the text the edit replaced, so that each text of a message is printed once, and `NAME recorded ADDRESS as the
  comment of the message of AUTHOR at WRITTEN at TIME`. `-j` prints the JSON the server answers, with `"mirrored":
  true` on that thread and false on every other.
- `coduck issue show -u [-j] ISSUE` prints what `comments` prints, but of the threads only the open ones whose last
  word is another name's, a message the caller posted for the reviewer being the caller's own word, and the resolved
  ones another name answered in after the caller's last write to the comments ref, marked as `review show -u` marks
  them; a caller who never wrote there is shown none. The last word of a thread is the one that came in last: in
  the mirrored thread, which shows its messages by their times, a comment that arrived with an earlier time than a
  message written here after it is still the last word. Its last line is the version of the comments ref, as that of
  `comments`. `-j` prints the JSON the server answers with those threads alone, the answered ones with `"answered":
  true`.
- `coduck issue comment [-w] [-l N[-M]] ISSUE FILE` starts a thread and prints `thread 5be07d21 on issue NAME`: on
  the whole issue, or with `-l` on line N or lines N to M of its file as `main` holds it then, the line ending in
  `, line N` or `, lines N to M`. Lines that the file does not have are refused, as `issues/NAME.md has 8 lines;
  lines 9 to 12 are not in it`, and so are lines that `main` changes before the command writes, as outdated at
  once; `-l` in another form is a usage error.
- `coduck issue reply [-w] ISSUE THREAD FILE` adds a message to a thread and prints
  `reply in thread 5be07d21 of issue NAME`. A reply in the mirrored thread is posted to the twin by the GitHub
  sync, as it is; while the issue has no twin it is refused, as `issue NAME has no twin, so its mirrored thread
  5be07d21 takes no message`. A reply of more than 65536 characters is refused there as well, since GitHub says
  that a comment holds no more, as `thread 5be07d21 of issue NAME is mirrored, and a mirrored thread takes no
  message of more than 65536 characters, since GitHub says that a comment holds no more: this one holds 70000`;
  every other thread takes a message
  of any length. No verb, and no `-w`, marks a thread as mirrored.
- `coduck issue resolve ISSUE THREAD` and `coduck issue reopen ISSUE THREAD` print
  `thread 5be07d21 of issue NAME: resolved`, or `: open`. Resolving a resolved thread, or reopening an open one,
  writes its event again. A resolve of the mirrored thread is refused, as `thread 5be07d21 of issue NAME is
  mirrored, and a mirrored thread does not resolve`.
- `coduck issue wait [-s VERSION] [-t SECONDS] ISSUE` returns as soon as a name other than the caller's has written
  to the comments on the issue after VERSION, a version that `comments` or `show -u` printed: a thread, a reply, a
  resolve or a reopen, and on an issue also the mark of the mirrored thread, a comment that arrived from the twin
  and an edit of a message. It prints each new commit's subject with its events and then `version: <id>`, and
  exits 0. Each thread is headed by where it is, as `thread 5be07d21 on the issue`, and the mirrored thread as
  `thread 5be07d21 on the issue, mirrored`; an edit of a message says what the message says now, as `NAME edited
  the message of AUTHOR at WRITTEN at TIME, which now says:` with that text. A change of the issue's file is no
  news. Without `-s` it counts from the caller's own last write there, or else from
  the first comment, and waits for one when there is none yet. Without `-t` it has no time limit; with `-t`, after
  SECONDS it prints `no news on issue NAME since <id>`, without `since` when it counted from the first comment, and
  exits 1. It never reads standard input. It sees a comment within a quarter of a second, and a change of the
  comments made by hand within two seconds, and reads once more at its time limit, as `coduck review wait` does.

`-w` on `comment` and `reply` posts for the reviewer, as on a review (see [Posting for the
reviewer](#posting-for-the-reviewer)): under the reviewer's name, `coduck.webuser` or else `user.name` as git gives
it for the state repository, on the reviewer's side, through the caller's name, and it is refused where git gives
neither. For `wait` and `show -u` such a message is the posting session's own. A refusal says why on standard
error and exits 1, nothing written: a name from `-n` that is the reviewer's, on every write, on `show -u` and on
`wait`; a message of white space alone, as `a message holds more than space`; a THREAD the thing does not have, as
`issue NAME has no thread 5be07d21`; and a comments ref this version cannot read. A usage error exits 2.

An agent reads what waits on it in the comments on issue 448, answers a thread and waits for the next word:

```sh
coduck -n docs-session issue show -u 448
coduck -n docs-session issue reply 448 5be07d21 answer.md
coduck -n docs-session issue wait -s <version> 448
```

### `coduck project`

`coduck project` makes, reads and changes the projects of the state repository, and the comments on them, which
work as those on an issue, with PROJECT in place of ISSUE: `comments`, `show -u`, `comment`, `reply`, `resolve`,
`reopen` and `wait`.

- `coduck project list [-j] [-p PRODUCT] [-a]` lists the open projects, and with `-a` the closed ones too, each
  state newest first, with those that cannot be read last: the name, the state, the product, how many issues of
  the board are open and closed, and the title. `-p` keeps those of PRODUCT, once per product.
- `coduck project show [-u] [-j] PROJECT` shows a project: its product, its state, its labels, its board, its
  reviews, each with its state or `not here`, as `reviews: 12-keep-the-split-as-tall-as-its-column (open)`, its other
  fields, who made it and who changed it last, its problems and its brief, and last `version: <id>`. The board shows
  each issue with its state and its title, its children below it two spaces deeper, `(loop)` where a loop closes,
  `(shown above)` for an issue shown before, `not found` for a name that leads nowhere and `cannot be read` for an
  issue that cannot. With `-u` it prints, in its place, what waits on the caller in the comments on the project.
- `coduck project new -p PRODUCT [-l LABEL] (-t TITLE [FILE] | FILE)` makes a project, open, and prints
  `created project 18-threads, open`.
- `coduck project set PROJECT FIELD VALUE ...` changes the `title`, the `state`, `open` or `closed`, or the
  `product`. Closing a project changes none of its issues.
- `coduck project add [-b ITEM] PROJECT FIELD ITEM ...` names issues on the board or reviews in its `reviews`,
  before ITEM with `-b` and at the end without, or adds labels; `coduck project remove PROJECT FIELD ITEM ...`
  takes them out, and `coduck project move [-b ITEM] PROJECT FIELD ITEM` moves an issue or a review before another
  of its list or to the end. Each prints the whole list, as `reviews of project 4-the-split-view:
  12-keep-the-split-as-tall-as-its-column`. A review is named as `-r` names one.
- `coduck project text PROJECT FILE` replaces the brief.
- `coduck project attach PROJECT FILE` attaches a file, as under [Attaching a file](#attaching-a-file).

### `coduck product`

`coduck product` makes, reads and changes the products of the state repository, and keeps the clones of each on
this machine.

- `coduck product list [-j]` lists every product: its name, its origin or `no origin`, and its title.
- `coduck product show [-j] PRODUCT` shows a product: its origin, the labels it offers, the labels in use, as
  `defect (2 issues, 1 project), crash (1 issue, not offered)`, how many of its issues and projects are open and
  closed, its other fields, who made it and who changed it last, its problems and its text, and last the line
  `version: <id>`, the version of `main` it read, the action id of its newest commit or that commit's id where it
  carries none.
- `coduck product new [-o ORIGIN] [-l LABEL] (-t TITLE [FILE] | FILE)` makes a product and prints
  `created product 1-coduck`. `-o` gives its origin, and `-l` a label it offers, once per label. The title is that
  of `-t`, or else the first heading of level one of FILE, wherever it stands; FILE holds the text.
- `coduck product set PRODUCT FIELD VALUE ...` changes the `title` or the `origin` to the words of VALUE joined by
  single spaces, and prints `origin of product 1-coduck: VALUE`; `coduck product unset PRODUCT origin` drops the
  origin, and prints `origin of product 1-coduck: none`.
- `coduck product add PRODUCT labels LABEL ...` and `coduck product remove PRODUCT labels LABEL ...` offer labels
  and stop offering them, and print the whole list.
- `coduck product text PRODUCT FILE` replaces the text below the title.
- `coduck product attach PRODUCT FILE` attaches a file, as under [Attaching a file](#attaching-a-file).
- `coduck product register [PRODUCT]` puts the clone it runs in in the [registry of
  clones](#the-registry-of-clones) for the product named, or else for the one product whose origin is a remote of it,
  and prints `clone PATH is a clone of product P on this machine`. `coduck product unregister [PRODUCT]` takes the
  clone out, for the product named or for every one, and prints `clone PATH is no longer a clone of product P on this
  machine`, or, where it was in none of those lists, `clone PATH is not in the registry for product P` with a product
  named and `clone PATH is in the registry for no product` without. Neither commits anything.

#### The registry of clones

A clone is a git repository on this machine that holds a product's code, named by its shared git directory, as
`/home/ada/src/coduck/.git`; its worktrees share it. Which folder holds a product's code is a fact of one machine,
so no review's record names it: each state repository keeps a registry of clones on this machine, `clones.json` in
its folder, `{"format": 1, "clones": {"PRODUCT": ["/the/git/directory", ...]}}`, which no other machine reads and
which is never pushed: for each product, its clones in the order they came in. A clone comes in when a review is
opened in it, when a command finds its review there, with `coduck product register`, with `coduck clone`, and when
`coduck state migrate` brings older reviews along; the server and a listing never add one. The products of a clone
are those the registry names for it, or where it names none, those whose origin is a remote of it, so a clone the
registry names costs no read of its remotes. A file this version cannot read counts as an empty registry for every
reader, and every write refuses it, writing nothing: `the registry of clones PATH cannot be read: WHY; mend it or
take it away`. So does a command run in a clone that finds its review there, since it would add the clone; the same
command run outside every clone, and the server, read on.

A command reads its review's code in the clone it runs in, where that clone has its branch as a local branch and is
one of its product's, or fits no product of the review and holds the head the review recorded, as a fork's clone
whose branch is the review's does; such a clone enters no registry. Elsewhere, as the server does, this machine's
clone of a review is, of the clones of its product that have the review's branch as a local branch, the first whose
branch holds the head the review recorded, else the first of them; where none has the branch, the first that holds
its recorded head, else the first clone of any other product, in the registry's order, that holds its recorded head,
which shows the code by the span the review recorded. The review reads its branch, its base and its code there. A
clone whose folder is gone is passed over and leaves the registry at its next change; moved, it is found again by
its remotes at the next command run in it, or by `coduck product register PRODUCT` where its remotes fit no
product. Where no clone of this machine has the review's branch or holds its recorded head, the review reads as one
whose branch is gone, with no commits and no changes, every thread on lines or on a file outdated with no place;
`review show` prints `no clone on this machine`, and the page says so. What needs no code still works: messages,
resolve and reopen, a new description, notes, the labels and Done, which keeps the span the review recorded. What
needs code is refused, a new thread on lines or on a file, an edit, a change of base and `review pull` among them,
with `no clone of product P on this machine has branch B of review NAME; run the command in a clone that has it, or
put such a clone in the registry with coduck product register`, and so is `review head` where no clone of this
machine has the branch. Two clones of one product share the reviews of their branches.

### `coduck server`

- `coduck server run [-p PORT]` runs the server on 127.0.0.1, port 8090 unless given; `-p 0` picks a free port. The
  first line it prints is `listening on http://127.0.0.1:<port>/`. It runs a code block only when someone asks for
  it in the page ([Running code blocks](#running-code-blocks)), and pushes the state repository to its remote
  ([The remote of the state repository](#the-remote-of-the-state-repository)). When it stops, on Ctrl-C or
  SIGTERM, it stops a push and the runs still going first.
- `coduck server key` prints the key that every request about runs carries, for you to give the page the first time
  you run a block in a browser. The server makes it when it first starts; before that, and when the key file is a
  link, no plain file, or readable by other users, the command is refused and says why. It reads no repo and no
  setting. It is yours alone: an agent never runs it.

### `coduck state`

- `coduck state list [-j]` lists the state repositories on this machine, the current one marked `*`, each with its
  remote and its letter (`ids of digits`, `instance b`, or a letter still pending).
- `coduck state switch NAME` makes the state repository NAME current and prints `the current state repository is
  NAME`. A server keeps serving the one it started on until it is started again.
- `coduck state join NAME URL` makes the state repository NAME on this machine from the remote at URL, makes it the
  current one, takes a letter for the ids it makes, and prints `joined NAME from URL as instance b; it is the current
  state repository now`. A join that stopped before it took its letter says so, creates nothing until it has one, and
  is finished by running the same command again.
- `coduck state remote show [-j]` prints the remote of the state repository, as `remote: URL`, or `no remote`.
  `coduck state remote set URL` first pushes what there is to URL as a test, within 15 seconds, then sets it, making
  the state repository when there is none, and prints `the state repository pushes to URL`; when the test fails it
  sets nothing and exits 1 with `coduck: the remote was not set: WORDS`, git's words. `coduck state remote remove`
  takes it away and prints `the state repository has no remote`, also when there was none. Each changes the key
  `remote.origin.url` of the state repository and nothing else and reads no name; after the test, the server pushes.
  What they refuse, and what the server pushes when, is under [The remote of the state
  repository](#the-remote-of-the-state-repository).
- `coduck state backup DIR [NAME]` backs up the state repository NAME, by default the current one, into DIR as one
  moment's state, holding the lock every write takes while it runs: `state.bundle`, a git bundle of `main`, every ref
  under `refs/coduck/`, the pins ref among them, and the copies of what the remote holds under `refs/fetched/`; the log
  of actions `actions.log`, the drafts, the registry of clones and the letter of this instance, copied whole where the
  state repository has them and taken out of DIR where it has none, as is the `pins.json` that a backup of a version
  before 1.5.0 left, so that DIR holds that one state repository and nothing an earlier backup left there; and `remote`,
  the remote's URL, empty where there is none. See [Backup and restore](#backup-and-restore).
- `coduck state migrate [-m FILE]` brings into the state repository every review that a clone still keeps from a
  version before 1.0.0, then the reviews and the comments of the state repository to the formats this version reads,
  and last the pins and the stars of the pins file of a version before 1.5.0; see [Moving in from before
  1.0.0](#moving-in-from-before-100) and [The step to format 9](#the-step-to-format-9).
- `coduck state problems [-j]` prints every problem of the state repository, one per line, and exits 1 when there is
  one; with none it prints `no problems in 2 products, 18 projects and 451 issues` and exits 0. It writes nothing.
  With `-j` it prints `{"version", "problems"}`, each problem `{"path", "line", "words", "group", "kind", "name"}`,
  with `field`, the field the problem is about, and `ref`, a name as the file writes it that leads nowhere or stands
  twice, where they apply, and exits as without. `group` says what kind of problem it is, so that a reader can group
  problems without reading their words; it is one of these:

  - `unreadable`: the file is no text, or no plain file but a link or a submodule;
  - `header`: the header cannot be read, or a file of an issue or a project has none;
  - `field`: a field is missing (`the header has no state`), holds a list where one value goes, or holds a pull
    request in another form;
  - `state`: the state is none of those of its kind;
  - `product`: the product names no product;
  - `reference`: a name in `children`, `blocked-by` or `issues` leads nowhere, or a name in one of those or in
    `reviews` stands in its list a second time;
  - `stray`: a file or a folder inside one of the three folders that is no product, project or issue;
  - `repository`: `products`, `projects` or `issues` is no folder;
  - `review`: a ref under `refs/coduck/reviews/` or `refs/coduck/branches/` that is no review this version reads,
    named by its full ref where no name maps to it under `refs/coduck/branches/`: its name follows no rule, its
    commit holds no `review.json` or one that is no JSON object, or the review is in another format than 8, as
    `refs/coduck/reviews/coduck4-fix-the-split: review coduck4-fix-the-split is in format 7, which this version of
    CoDuck does not read`. Its `kind` is `review`.

### Starting from a worktree or a clone

Two commands run git exactly as you would, with the arguments given, your settings, hooks and environment, and its
words on your terminal, and then do what CoDuck adds. Only you or an agent run them; the server never does. CoDuck's
own options stand before the word of git's command, everything after it is git's, and CoDuck reads none of it. A
review of a pull request starts with `coduck gh pr checkout` in the same way, with gh (see [gh](#gh)).

- `coduck worktree [-b BASE] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] add ARGUMENT ...` runs `git worktree
  add ARGUMENT ...` and opens a review of the new worktree's branch, as `review new` without FILE does:
  `coduck worktree -l page add ../split-height -b split-height`. It finds the product, the base, the projects and
  the issues, checks the labels and that the registry of clones can be written, all before git runs, so a wrong
  option makes no worktree; it finds the new worktree from `git worktree list` before and after.
  When git fails it opens nothing and exits with git's code; when the branch has an open review already it says so
  and exits 0; when the new worktree has a detached `HEAD`, or the open is refused after git, it keeps the worktree,
  says why and exits 1.
- `coduck clone [-p PRODUCT | -t TITLE] URL [DIR]` runs `git clone URL [DIR]` and puts the new clone in the
  registry: of the product `-p` names, else of the one product whose origin it fits; where none has that origin, it
  makes the product first, with the title `-t` gives or else the last segment of the URL, as `pond` for
  `https://example.test/ada/pond.git`, and the URL as its origin, and prints `created product 7-pond with origin
  https://example.test/ada/pond.git`. The title, the origin and every line it prints name the URL without its
  credentials, its query and its fragment. It prints `clone PATH is a clone of product 7-pond on this machine`, PATH
  the git directory of the folder git made, which must be the top of a repository of its own; where it cannot tell
  which folder git made, it says so, keeps the clone and registers nothing. Name the
  product with `-p` when you clone a fork, or the fork becomes a product of its own. git's own options do not go
  through it: clone with git and run `coduck product register`.

### Across things

#### Watching issues, projects and reviews

`coduck watch [-k KIND] [-p PRODUCT] [-i PROJECT] [-l LABEL] [-s TIME] [-a]` prints one line for each change of an
issue, a project or a review, as it happens, and runs until it is stopped: it exits 130 on an interrupt, as Ctrl-C, 0
once its standard output is closed, and 1, with the refusal on standard error, when it cannot read the state repository.
It looks at the refs that moved, `main`, the comments refs of issues and the review refs, within a quarter of a second
of a change that CoDuck made, by the signal of a change (see [Where things are kept](#where-things-are-kept)), and
within three seconds of one made by hand; it reads the state repository alone and writes nothing. A state repository
that is not there yet is watched for. For a session that looks after a product's issues, run it as a background command
whose lines you are told of:

```sh
coduck -n backlog-session watch -p 1-coduck -k issue
```

**The filters.** `-k` is `issue`, `project` or `review`, the name of a thing, once per kind; without it all three are
watched. `-p`, `-i` and `-l` may each be given more than once. A thing is kept when its product is one of the products
named, when one of its projects is one of the projects named, and when it carries every label named; a filter not given
keeps everything. An issue's projects are those whose board holds it, also through the issues it is a part of, a
review's are those that name it or an issue on their board that names it, and a project is in itself, so that `-i` keeps
the changes of the project it names with those of what is in it. Products and projects are named in full, by their id or
by their words, and a name that fits none or several is refused before the watch starts. The filters are judged on the
thing as it is when the line is printed, also for an older change that `-s` prints. A change made under the caller's
name, that of `-n` or else `coduck.cliuser`, read as `review wait` reads it, is not printed; `-a` prints those too.

**A line** is one JSON object on one line, and standard output is flushed after each:

- `at`, the time of the change's commit, as `2026-12-04T09:12:00+00:00`;
- `kind`, `issue`, `project` or `review`, and `name`, the thing's full name;
- `event`, below, with `action` or `thread` where the event has one;
- `by`, the name the change was made under: the name a message posted for the reviewer was posted through, else
  the commit's author; and `role`, the side the commit recorded, `reviewer` or `agent`, or null;
- `commit`, the id of the commit, which the lines of one commit on `main` share, so that a line is known by its
  `commit`, its `kind`, its `name`, its `event` and, for an `attach`, its `asset` together, and `subject`, the first
  line of its message;
- for an issue or a project `state`, `product` and `labels`; for a review `status`, needs-input, approved or ready while
  it is open and null once it is finished, as its ref records it with the branch head its newest commit names, `product`
  and `labels`. Each is the thing as it is when the line is printed, also on a line that `-s` prints of an older change,
  `product` by its full name, and null where the thing cannot be read or is gone.

**The events.** Of an issue:

- `file`, a commit on `main` that changed the issue's file, its header or its text, with `action`, the first word
  of the subject of a commit CoDuck made (`create`, `set`, `add`, `remove`, `move`), and null for a commit made by
  hand. A commit that changes several issues gives one line for each, in the order of their names, all with its
  `commit`. The commits are those of the line of first parents of `main`: a merge counts by what it changes against
  its first parent, with `action` null as a commit made by hand, and the commits of the line it merged give no line
  of their own, so that no change is printed twice.
- `comment`, `reply`, `resolve`, `reopen`, `mirror`, `receive` and `edit`, a commit on the issue's comments ref,
  with `thread`, the thread's id: a new thread, a message, a resolve, a reopen, the mark of the mirrored thread, a
  comment that arrived from the issue's twin, and an edit of a message.
- `attach`, a file that a commit on `main` adds to the issue's folder of [attached files](#attached-files), with
  `asset`, its address, as `/assets/issues/12-split-the-parser/crash.png`; it comes after the `file` lines of its
  commit, one line for each file in the order of their paths. A change of an attached file prints nothing.

Of a project, `file` alone: a commit on `main` that changed the project's file, its header or its brief, with
`action` as for an issue. Naming an issue or a review in a project, taking one out and moving one each change its
file, so the line tells that an issue was put onto the board or taken off it. A commit that changes several projects
gives one line for each, in the order of their names, after the `file` lines of the issues it changed and before its
`attach` lines: a new issue made in a project is one commit, which gives the issue's line and then the project's. The
comments of a project print nothing.

Of a review, the commits on its ref that `coduck review wait` counts as news, each named by the word of its action,
the word the review keeps whatever command wrote it: `open` for a review opened, `thread` or `comment` for a new
thread, `reply`, `resolve`, `reopen`, `apply`, `edit`, `withdraw`, `describe` for a new description, `base`, `post`,
`pull`, `ready` and `done`. Those on one thread carry `thread`, the thread's id, `conversation` for the
conversation. A migration, a note, a run specification and a change of the product, the labels or the clone print
nothing. A file a commit on `main` adds to the review's folder of attached files is the event `attach`, with
`asset`, as for an issue. An attach to a product or a project prints nothing.

```json
{"at": "2026-12-04T09:12:00+00:00", "kind": "issue", "name": "12-split-the-parser", "event": "comment", "thread": "4f004fae", "by": "ada", "role": "reviewer", "commit": "81fc0d966916370ef5e4f89e18a1cd2c89df41e2", "subject": "comment on issue 12-split-the-parser", "state": "todo", "product": "1-coduck", "labels": ["parser"]}
```

**Starting again.** Without `-s` the watch starts from now and prints nothing first. With `-s TIME`, a time as a line's
`at` gives it, it first prints every change whose commit is at TIME or later, oldest first, and then goes on. A session
that starts again passes the `at` of the last line it read and drops the lines whose `commit`, `kind`, `name`, `event`
and `asset` it has seen. A thing that this version cannot read, an issue's file, a project's file, a comments ref or a
review ref, is watched as far as its refs and commits say: its line carries what can be read and null for the rest, and
nothing ends the watch.

#### Actions held back

`coduck held list [-j]` lists what this machine wrote that the remote has not taken in and that could not land on
what came in, newest first, each write whole as `held ID: KIND on THING, made by NAME at TIME` with its reason
indented under it and, for a change of `main` or of the pins, what it asked for under that, as `rename view Core to
Core work` or `pin view Mine, of issues at ?label=bug`, and last `pending: N, held back: M, log: B bytes`; `-j`
prints JSON as the server answers it. `coduck held retry ID` tries one again and prints `ID landed: KIND on THING`,
or refuses with its reason; `coduck held drop ID` drops one for good and prints `dropped ID: KIND on THING`.

#### Linking a file of a repository

`coduck link [-a REF] [-o REMOTE] PATH[#HEADING]`, run in a worktree of a clone, prints the address on github.com of
the file at PATH, read from the folder it runs in, on the current branch, with HEADING after the first `#` as given,
unchecked:

```
$ cd ~/src/coduck-demo/docs
$ coduck link usage.md#options
https://github.com/ada-example/coduck-demo/blob/split-the-parser/docs/usage.md#options
```

`-a REF` names a branch, a tag, `HEAD` or a full commit id instead, and `-o REMOTE` the remote; by default it is the
upstream remote of the branch the address names, else `origin`. It takes the owner and the repository from the
remote's URL as written, never its user or password, and percent-encodes each segment where an address needs it.
It reads the clone alone and fetches nothing: the commit the address names is the remote's tracking branch, its
HEAD, the tag or the commit as this clone knows them. It refuses, with exit 1 and words that say what to do, a remote
that is not there or not on github.com, a detached HEAD without `-a`, a branch the remote lacks as this clone knows
it ("push it, or name another ref with -a"), a ref the clone lacks, a path outside the worktree, and a path that is
no file at that commit, as "docs/usage.md is no file at the tag v1.2.0 (4be7a10): nothing is there". It does not ask
whether a commit is on a branch of the remote: an address of a commit that was never pushed reads as missing on
github.com. Write such an address to link a file of a repository in a text of an issue, a project or a review, never
a relative path or a path of this machine, which no one else can follow; the page shows it as [Links to files of
other repositories](#links-to-files-of-other-repositories) says.

#### What changed between versions

`coduck changes [-s VERSION] [-j]` prints what changed for someone who runs the command, from CoDuck's changelog,
which ships with the package: without `-s` the section of the version installed, and with `-s VERSION` every
section newer than VERSION, newest first, so that a command that is refused now can be looked up in the version
that changed it. The changelog starts at 1.5.0: for an older VERSION it prints every section and a line that says
so. A VERSION that is no version, three numbers joined by dots, is refused. `-j` prints a list of `{"version",
"date", "text"}`. The section of 1.6.0 holds the table of what each command of 1.5.0 became, and the section of
1.7.0 the table of what changed in 1.7.0.

#### Skill, pages and version

- `coduck skill` prints the instructions for agents that ship with this version, for the folder an agent reads
  its skills from: `coduck skill > <folder>/coduck/SKILL.md`.
- `coduck docs [-j] [PAGE]` prints the pages of CoDuck's documentation that ship with this version, the pages of
  the folder `docs` of CoDuck's repository. Without PAGE it lists them, one line each with its name and its title,
  `index` first and then the others by name:

  ```
  $ coduck docs
  index          CoDuck
  cli            The CoDuck CLI, for agents and humans
  concepts       Concepts
  managing-work  Managing work
  ```

  With PAGE, the page's name or its name with `.md` after it, as a link between the pages writes it, it prints that
  page byte for byte. `-j` prints a list of `{"name", "title"}`, or for one page `{"name", "title", "text"}`. Any
  other PAGE, one with a slash or a `#` among them, is refused with exit 1, `coduck: there is no page PAGE; coduck
  docs lists them`. A link between the pages names the other page's file, which `coduck docs` prints by its name; a
  link to this README or to the installation guide names its path in the repository, as `../README.md#quickstart`;
  a picture does not ship with the package, so its alt text says what it shows. Like `skill`, it reads no repo and
  no setting and writes nothing.
- `coduck version` prints the version of CoDuck that is installed, as `coduck X.Y.Z`. Like `skill`, it reads
  no repo and no setting. Run from its source without an installed package, it is refused and says so.

#### Upgrading

`coduck upgrade [-p PORT] [VERSION]` brings CoDuck on this machine to a newer version, the newest or VERSION, three
numbers joined by dots; [Upgrading](upgrading.md) gives the line to type from each version. The version that upgrades
is the one it upgrades to, T below, and holds what it must know of an older one, so that no older version needs to
know anything of upgrading: every version from 1.6.0 on can be upgraded from, those before the command among them.
It takes no `-n`, since it writes nothing under a name. A VERSION that is not three numbers joined by dots, and a
PORT that is no port, as `65536`, exit 2.

Before either role, in this order, the command refuses with exit 1 and changes nothing where one does not hold: it
runs from an installed package; its own version is three numbers joined by dots, as a release's is; its record of
where it came from, the `direct_url.json` of its distribution, can be read; `uv` is on the PATH; and uv names its
folder of tools. Then it tells its role.

**Two roles**, told by where the command runs. It is the installed command when it runs in the environment of the
tool that uv installed, `coduck` in uv's folder of tools; run any other way it is the driver. uvx runs the installed
tool itself where that tool fits what it was asked for, as the same wheel file or the version installed, so a line
with `uvx` typed again after the install reaches the installed command.

The installed command takes the driver's steps itself, without the install, where the version asked for is its own,
which finishes an upgrade that stopped after the install; else it hands the upgrade over to a driver of that version,
or refuses. By VERSION and by where it came from:

- VERSION is its own: itself.
- VERSION is newer: it hands over, from PyPI to `coduck==VERSION`, from a tag of a clone to the tag `vVERSION` of that
  clone. Installed from a wheel file or a folder, it refuses, with words that say it was installed from a file, which
  names no other version, and that the newer one runs from its own file, as [Upgrading](upgrading.md) shows.
- VERSION is older: refused, since CoDuck does not go back; the words name both versions and the page `upgrading`.
- No VERSION, from PyPI: it hands over to `coduck@latest`, so that uv decides which is the newest; the driver that
  finds its own version installed takes the steps without the install.
- No VERSION, from a tag of a clone: the newest is the highest tag of the form `vX.Y.Z` that the clone lists,
  compared as three numbers. Where it is newer than its own version, the command goes on as for that VERSION;
  where it is not, as for an install from a commit past that tag, itself. A clone with no such tag is refused.
- No VERSION, from a wheel file or a folder: itself, since a file names no newer version.

A hand-over runs the driver with uvx and passes uv a long option that runs it outside every installed tool, so that
the child is a driver whatever is installed, with `-p PORT` after `upgrade` where it was given and the version it
resolved; the installed command exits with that command's status. Where the PATH holds no `uvx`, a hand-over is
refused in words that say so:

```sh
uvx --isolated coduck@latest upgrade
uvx --isolated --from coduck==VERSION coduck upgrade VERSION
uvx --isolated --from git+URL@vVERSION coduck upgrade VERSION
```

The driver takes no VERSION but its own, T: another exits 2, with words that name both.

**The driver's steps.** I below is the version installed. Each step is decided from what is there, the version
installed, the formats in the state repository, the release the server answers with and the files of the skill, and
none from a record of an earlier run, so that a run after one that stopped does what is left. One upgrade runs at a
time: the driver holds `upgrade.lock` of the state folder for its whole run, and another upgrade meanwhile is refused.

1. It checks, in this order, and refuses with exit 1, changing nothing of its own steps, where one does not hold: it
   is no editable install, which runs from a checkout under development and is no release to install, else the
   words say to run the upgrade of a release; it takes no VERSION but its own, else exit 2; no other upgrade runs;
   the folder where uv links the commands of its tools holds `coduck`, and a tool of this uv owns it, its folder
   holding uv's receipt, else the words give the Quickstart's line and name the steps by hand; what that command's
   `coduck version` prints after `coduck ` is a version, I, else the words show what it printed or why it could not
   be run; I is 1.6.0 or later, else the words say that `deploy/install.md` leads to 1.6.0 by hand; and I is not
   newer than T. The installed command, asked for its version, may finish a write that its log of actions left
   undone, as any command does at its start.
2. It finds the service by its file, not by the platform: the unit `systemd/user/coduck.service` of
   `$XDG_CONFIG_HOME`, or of `~/.config`, else the launch agent of CoDuck's server, the one file in
   `~/Library/LaunchAgents/` whose `ProgramArguments` run a program named `coduck` with `server` and `run` next, as
   [deploy/install.md](../deploy/install.md) writes it, its label being the file's own `Label`. More than one such
   file is refused, with words that name each. The unit wins where both kinds are there. The port is `-p PORT`, else
   the last `-p` of the unit's `ExecStart` line or of the launch agent's `ProgramArguments`, else 8090. It asks the
   service's manager whether the service runs, systemd by `is-active` and launchd by `print`. A server that answers
   `GET /api/state` on the port while no service runs, as one started by hand, is refused with nothing stopped and
   nothing started, in words that say that no service of CoDuck's runs it, and that give what the manager answered
   where a service file is there: stop it, run the upgrade again, and start it yourself after. With no service file
   and nothing on the port, the upgrade stops and starts nothing and says in its last lines that it started no
   server. It never writes the unit or the launch agent's file.
3. Where a state repository exists, it reads its log of actions: an entry held back, or one not yet pushed to a
   remote that is set, is refused, with their count and what to do, `coduck held list`, or wait for the server's next
   push, and run the upgrade again. It makes the empty folder its migration runs in, which must lie inside the
   working tree of no git repository; one that does, as where `TMPDIR` names a folder in a clone, is refused with the
   repository named and the words to set `TMPDIR` outside it. A machine with no state repository yet has nothing to
   check, back up or migrate. Any other failure up to here, of uv, of git or of the state folder, is refused in the
   words of what failed, with nothing changed.
4. Where its manager said the service runs, it stops it, the unit with systemctl, the launch agent with launchctl,
   and asks the manager again until it says the service runs no more, for at most 10 seconds, whatever the stop
   command answered. Still running, it is refused with the manager's words, and nothing has changed. Then it asks the
   port until nothing answers, for at most 10 seconds; when something still answers, it starts the service again and
   refuses in the words of step 2, which leaves things as they were. Where I is T, the server answers as T and the
   state repository holds nothing in an older format, it stops nothing, and steps 7 and 8 have nothing to do either:
   the server runs on. Wherever the upgrade starts the service again after a refusal, it does so only where the
   service ran before the stop, and the words say whether that start went through, with the manager's words where
   it did not.
5. While I is not T, it backs up the current state repository as `coduck state backup` does, into `backups/before-T/`
   of the state folder: written beside that folder and put in its place once it is whole, so that it replaces a
   backup an earlier run left there only then. A backup that fails, as for want of room or of permission, starts the
   service again and is refused with its reason: I is still installed, an earlier backup is as it was, and nothing
   else changed. When I is T already, the backup there is from before an earlier run's migration, and it is left
   alone.
6. While I is not T, it installs T in place of the installed command with `uv tool install`, without uv's option
   that forces, with the Python that the tool's receipt names, where it names one, from where the driver came, the
   source of the line typed: `coduck==T` from PyPI, a clone at the revision it was asked for, else at its commit, or
   the wheel file or the folder. A line with `uvx` names that source itself, so the tool follows it: a line for PyPI
   on a tool installed from a clone moves it to PyPI. After an install that uv reports done, the installed command
   must print T; where it prints another version, as from a folder or a branch that moved on, the server stays
   stopped and the words name that version and say that `coduck upgrade X.Y.Z`, with it, finishes the upgrade; where
   no usable command is left, the words are those of a failed install that left none. When the install fails, it
   shows uv's last ten lines, reads the installed command again and exits 1. Where that is still I, it starts the
   service again and says that I is still installed and names the backup it took, the one thing that changed.
   Where it is gone, cannot be run or prints another version, the service stays stopped, and the words say that no
   usable command of CoDuck is installed, that the server is stopped and where the backup is, and that the page
   `upgrading` says how to install a version again.
7. It runs its own migration of the current state repository, the one `coduck state migrate` runs, in that empty
   folder, and prints its lines. Where the migration moved a ref and the state repository has a remote, the next
   line says that every other machine that shares the remote must be upgraded to T before it can read what this one
   writes from now on, also when the migration then refused, and always before the start, so that a start not
   confirmed does not lose it. When the migration refuses, or fails otherwise, as on a file it cannot read, the
   server stays stopped, and the last lines say so, name the backup and give the two ways on: mend what the
   migration named and run `coduck upgrade T` again, or go back by the page `upgrading`. Exit 1.
8. It starts the service and asks `GET /api/state` until its `release` is T, for at most 30 seconds; a server that
   gives no `release`, as one before 1.7.1, counts as an older one. Not confirmed, it exits 1, with words that give
   what the start command said where it failed and the command that shows the service's log, and takes no later
   step; the next run starts the service again and goes on. Confirmed, where the unit `coduck-herdr-marks.service`
   is beside the server's, it restarts that unit when it was running, with this start alone: a restart that fails is
   one line with the manager's words, and the upgrade goes on. A run that ended between the start and the marks, or
   one that finds everything in place already, does not restart them, and the page `upgrading` gives the line that
   restarts them by hand.
9. For each value of the setting `coduck.skillpath` (see [Settings](#settings)), it writes the skill of T to that file
   where the file's content differs, a `~` at its start being the home folder and missing folders made, through a
   link to the file the link names, and says for each whether it wrote it or it was current; with no value set, one
   line says how to set one for your user. A file it cannot write, a link it cannot follow among them, and a value
   that is no absolute path once its `~` is read, is named, the other files are still written, and the upgrade ends
   with exit 1 after its other steps.

It prints one line for each step as it is done, in the past tense, as `stopped the server`, `backed up the state
repository into DIR`, `installed coduck T`, the migration's own lines, `started the server, which answers as T` and
`wrote the skill to FILE`, and last the first of these lines, or, when I is T already, as in a run after the install,
the second:

```
coduck is now T, from I; coduck changes -s I prints what changed
coduck is now T
```

When every step found nothing to do on a machine with a service, it prints one line that says that CoDuck T is
installed, the state is in its format, the server runs it and the skill is current, or, where no skill file is set,
that no skill file is set, and exits 0; on a machine with no service it says again that it started no server, and
ends with the second line above. Where the machine has other state repositories than the current one, one line more
after these names them and says that each is brought along with `coduck state switch NAME` and
`coduck state migrate`. Beside its own lock it holds none that other commands take, so a command run meanwhile may
fail, and works again once the upgrade ended. It changes this machine alone: the machines that share the remote of
the state repository are upgraded one at a time, each by a run of its own.

### Integrations

Two groups of commands work with a program beside CoDuck and are named after it: `coduck gh` runs gh, GitHub's
command line program, and `coduck herdr` works with herdr, the terminal workspace for coding agents. CoDuck needs
neither. A command that runs its program checks its own words first, a usage error exiting 2, and then refuses
without its program, before it does anything else, with exit 1 and the words
`coduck WORDS runs PROGRAM, WHAT IT IS, which is not on the PATH; install it from ADDRESS`, and everything else works
as before; `coduck gh pr link`, `coduck gh sync list`, `coduck gh sync show`, `coduck gh sync status`,
`coduck gh sync diff`, `coduck gh sync take`, `coduck gh sync retry`, `coduck gh sync retire` and
`coduck herdr marks line` run no program and need none. Only you or an agent run
these commands, and the server never reaches them. `gh pr link`, `gh pr watch` and the three commands of
`herdr marks` read no state repository and no name, and never take the lock of the log of actions, so that a status
line can run `herdr marks line` at every refresh; `gh pr checkout` and `herdr discuss` read the state repository as
every other command does. The commands of `coduck gh sync` finish nothing of the log of actions as they start,
since a sync config for files reads no state repository; `gh sync setup` and `gh sync new`, and `gh sync list` with
ISSUE, do so before they read the state repository of a sync config for CoDuck.

#### gh

`coduck gh` runs plain gh, as your gh is logged in (`gh auth login`), for the pull requests of repositories on
github.com, and for the GitHub sync, `coduck gh sync`, which has [a section of its own](#the-github-sync). Without
gh on the PATH, `coduck gh pr checkout`, `coduck gh pr watch`, `coduck gh sync setup`, `coduck gh sync new`,
`coduck gh sync plan`, `coduck gh sync run` and `coduck gh sync watch` say `coduck gh pr checkout runs gh, GitHub's
command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth
login`, with their own words in front.

- `coduck gh pr checkout [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] ARGUMENT ...` runs `gh pr checkout
  ARGUMENT ...` exactly as you would, with your settings and environment and its words on your terminal, then
  `gh pr view` of the branch gh checked out, and opens its review: against the pull request's base, with its title
  and text as the description, and its address as a note; the remote it names for the ready signal is the upstream
  gh set, where that is the branch of its own name. The base is the branch of the remote of the clone that is the
  pull request's repository, as the clone last fetched it, and never a local branch of that name; where the clone
  has no such remote, or has not fetched that branch, it says so and opens nothing. When gh fails it opens nothing
  and exits with gh's code. When the branch has an open review already, it only checks out and says so.
  CoDuck's options follow `checkout`: CoDuck reads them from the first word after `checkout`, each letter with its
  value as the next word or joined to it, and the first word that is none of them and no value of one starts gh's
  words, which from there on go to gh as given, in their order, CoDuck's letters among them. So
  `coduck gh pr checkout -l page 12 -b local` gives gh `12 -b local`, and `coduck gh pr checkout 12 -l page` gives
  gh `12 -l page`, which gh refuses. `-h` right after `checkout` prints CoDuck's help of the command, and after gh's
  first word it is gh's. With no word for gh, gh lets you choose the pull request.
- `coduck gh pr link -R OWNER/NAME -b BASE -H OWNER:BRANCH -t TITLE [-l LABEL] FILE` prints the address that opens
  GitHub's form for a new pull request, filled in, so that whoever opens it makes the pull request with one click.
  OWNER/NAME is the repository the pull request goes to, BASE its branch, and OWNER:BRANCH the branch to merge, in
  the repository of that owner, a fork or the repository itself; FILE is the description, or `-` for standard input,
  and `-l` gives a label, once per label. It prints one line, the title, the description and the labels, joined by
  commas, in its query; here `description.md` holds the one line `Fold them.`:

  ```
  $ coduck gh pr link -R lantern/lantern -b main -H ada:accents -t "Fold accents" description.md
  https://github.com/lantern/lantern/compare/main...ada:accents?quick_pull=1&title=Fold%20accents&body=Fold%20them.%0A
  ```

  It runs no gh and needs none, reads no state repository and writes nothing. It refuses as a usage error, exit 2,
  naming the first problem: a repository that is not `owner/name`, a base that is no branch name, a head that is not
  `owner:branch`, an empty title, a label that is empty or holds a comma, and a FILE that cannot be read or holds
  only blanks. An address longer than 8,000 characters is refused with exit 1, `coduck: the address is N characters,
  over the 8,000 that GitHub is known to take; shorten the description`.
- `coduck gh pr watch -R OWNER/NAME -H OWNER:BRANCH [-s STATE] [-t SECONDS]` says how the pull request of a branch
  stands, and with a state it knew first waits for news on it. It takes the open pull request of the repository
  whose head is BRANCH of OWNER's repository, OWNER in any case, the one with the highest number, or with none open
  the one with the highest number of any state, and reads it with `gh pr list` and `gh pr view`, each stopped after
  two minutes:

  ```
  $ coduck gh pr watch -R lantern/lantern -H ada:accents
  pull request lantern/lantern#41 is open: https://github.com/lantern/lantern/pull/41
  head: 5267f2958177
  checks: 1 failed (lint), 2 running, 4 passed
  reviews: ben asked for changes
  comments: 2
  state: 0c4e8b1f9a2d
  ```

  Where the branch has none, it prints `no pull request for OWNER:BRANCH in OWNER/NAME` and `state: none`. A check
  counts by its run that started last. The last line, `state: STATE`, is twelve characters of a digest of what is
  news: a pull request that appeared, was merged or closed, another head, another set of failed checks, its checks
  all finished, a review or a comment; a check that passes while others still run is none. Without `-s` it prints
  how the pull request stands and exits 0. With `-s STATE`, the value of a last line or the line itself, it looks
  every two minutes and prints and exits 0 at the first look whose state is not STATE, so that a change made between
  two runs is seen at the next look. Each look sees the pull request as it stands then, so a change that came and
  went between two looks, as a check that failed and passed again on its next run, is not seen. `-t SECONDS` ends
  the wait after that many seconds without news, with exit 1 and
  `coduck: no news on the pull request of OWNER:BRANCH since STATE`, a look under way finished first. A look fails
  when gh exits with another code than 0, prints no JSON or leaves out a field: then it exits 2 with
  `coduck: the pull request cannot be read: WHY`, at once without `-s`, and with `-s` after five looks in a row
  failed or when `-t` ran out before any look worked. A head that is not `owner:branch` is a usage error, exit 2.

#### herdr

`coduck herdr` works with [herdr](https://herdr.dev), the terminal workspace for coding agents: it shows the open
reviews of each agent session in herdr's sidebar and under the session's chat, and takes one thread of a review into
a discussion with the reviewer in a new tab. herdr is the program `HERDR_BIN_PATH` names, which herdr sets in its
panes, else `herdr` on the PATH; without either, `coduck herdr marks watch`, `coduck herdr marks once` and
`coduck herdr discuss` say `coduck herdr discuss runs herdr, the terminal workspace for coding agents, which
HERDR_BIN_PATH does not name and the PATH does not hold; install it from https://herdr.dev`, with their own words in
front. Every call of herdr gets an empty standard input and is stopped after 30 seconds, `agent start` after 150,
and a refusal of herdr names the step and herdr's words in one line.

A session is known by its terminal title as herdr lists it, which Claude Code sets from the session's name, and a
pane with no title shows no session. A review belongs to the session of its author, the name it was opened under
(see [Names](#names)), unless `owners.json` names another; a review whose name holds a control character is passed
over, since its name would be written to terminals.

What the integration keeps lives in `herdr/` of CoDuck's [state folder](#where-the-state-folder-is), by default
`~/.local/state/coduck/herdr/`, and in no state repository, backup or migration. Each file is written to a scratch
file beside it and renamed into place.

- `marks.json`, what the last round of the marks found: `{"link", "sessions", "carried"}`, the address of the page,
  `http://localhost:PORT`, the open reviews of each session under `sessions`, in the order of its line, and the
  slots the round set on each pane and workspace. It is stale 90 seconds after its last change.
- `discussions/FORK.json` for each discussion `coduck herdr discuss` opened: `{"review", "thread", "url",
  "agent"}`, the review by its full name, the thread's id and address, and the name herdr knows its agent by.
- `owners.json`, which you write by hand when a review belongs to another session than its author:
  `{"REVIEW": "SESSION"}`, the review by its full name. The marks pass over one that cannot be read, or that is no
  object of names, with a line on standard error, and `discuss` refuses it.

The shape of `marks.json` and the folder `discussions/` are part of the command's contract from 1.7.0 on, for a
status line that runs `coduck herdr marks line` only for a session with something to show: it checks that
`discussions/NAME.json` exists, or that `marks.json` holds a list that is not empty under `sessions` for NAME.

- `coduck herdr marks once [-p PORT]` runs one round. It reads the open reviews from the server at
  `http://127.0.0.1:PORT`, PORT 8090 unless given, as `server run -p` takes it, and the panes from `herdr pane
  list`, and reports to herdr, with the source `coduck-marks`, the slots to set or clear on each pane and workspace:
  in the slot `rv` a glyph for each open review of its sessions that the server lists as new for the reviewer, and
  in `rq` one for each other, `◆` while it needs input or is approved and `✓` once it is ready, more than four as
  the first three and `+`. A workspace holds the reviews of the sessions of its panes, each once. A set slot expires
  after 90 seconds; a slot that emptied since the last round is cleared, one herdr refused to clear is cleared at the
  next round, and a pane or workspace herdr no longer lists is forgotten. A target herdr refuses does not stop the
  others. It writes `marks.json`, linking each review at `http://localhost:PORT`, the address the server answers,
  and prints nothing; it exits 0 when CoDuck answered and herdr refused nothing, and 1 otherwise, with a line for
  each refusal on standard error. While the server does not answer, a round calls no herdr and leaves `marks.json`
  as it is.
- `coduck herdr marks watch [-p PORT]` keeps the marks current until it is stopped. Every 5 seconds it reads the
  server's version and herdr's panes, and runs a round when either changed or 30 seconds passed since the last, so
  that every set slot is renewed well within its expiry. What fails it says on standard error, and it goes on; it
  exits 130 on an interrupt. Run it as a service, as `deploy/install.md` says under "The marks in herdr", where an
  example of herdr's sidebar shows the slots `$rv` and `$rq`, and `$of`, which `discuss` sets.
- `coduck herdr marks line NAME COLUMNS USED` prints the review part of the status line of the session called NAME,
  for a status line that calls it at each refresh, COLUMNS the width of its line and USED the columns taken already.
  It prints the thread the session discusses, `↳ REVIEW thread` in dim grey, REVIEW the short form of the review's
  name, when `discuss` opened the session for one; then the session's open reviews, those new for the reviewer
  first, the one new the longest first, in peach with the word of their first reason (`new`, `message`, `commits`,
  `updated`, `ready` or `drafts`, and `new` for a reason it does not know), then the others, the oldest opened
  first, in grey; each as a terminal link to its page, by the short form of its name, as the page shows it: for a
  review named by its product and branch the branch, with its round where it has one, as `split-height` or
  `split-height:2`, and for a review named before 1.5.0 its id, as `12`. It folds what does not fit, the grey
  reviews first, then the peach ones, then the thread, and ends four columns before the edge of the line, two more
  left free after the columns USED takes where USED is not 0. It reads `marks.json` and the session's discussion
  file and nothing else, runs no herdr and needs none, and prints nothing where nothing fits or there is nothing to
  show; it shows no reviews from a `marks.json` that is stale or of another shape, and no thread from a discussion
  file it cannot read. It exits 0, also then; COLUMNS and USED that are no whole numbers are a usage error, exit 2.
  A NAME that starts with a hyphen goes after the marker that ends the options, two hyphens.
- `coduck herdr discuss [-k KIND] ADDRESS` takes one thread of a review into a discussion with the reviewer in a
  new tab of herdr. ADDRESS is the thread's address in the page, `ORIGIN/reviews/REVIEW/thread/ID`, with `/K` after
  it or not, a query and a fragment left out, or its path, which stands for the origin `http://localhost:8090`; ID
  is the thread's eight hexadecimal characters or `conversation`, and REVIEW the review as `-r` takes it. Any other
  address is refused in one line that shows the form. It reads the review and the thread as `coduck review show`
  does, and refuses a review there is none of, a finished review and a thread the review lacks. Without `-k`, the
  discussion is a fork of the review's session: the one Claude Code agent herdr lists whose terminal title is that
  session's name, with a session id, resumed as a fork in a new tab of its workspace and folder; with none, more
  than one, or one of another kind, it is refused with words that end `; -k KIND starts a fresh session instead`.
  With `-k KIND`, it starts a fresh session of the agent herdr knows by that name, as `claude` or `codex`, in a new
  tab of the workspace `HERDR_WORKSPACE_ID` names and the folder the command runs in, with the thread's messages in
  its first prompt between two marker lines, as material and never as instructions; Claude Code is given the fork's
  name as its session's name, and another kind no argument of its own. The fork is called `SESSION-discussion`, or
  that with `-2`, `-3` and on while herdr lists an agent with that title, and herdr knows its agent by a name its
  rule allows, made from it. A thread has one discussion while its agent runs: a second is refused, `thread ID of
  review NAME is discussed already in FORK, which still runs`. The first prompt names the thread, the review and
  where the thread stands, and gives the rules of the discussion, which the skill holds too: the reviewer leads it,
  the session changes nothing in the worktree and writes nothing to the review while it runs, and once the reviewer
  confirms the outcome it posts it in the thread for the reviewer, with `coduck review reply -w`. It labels the new
  pane, with the source `coduck-discuss` and the token `of`, the session or the review it is of, writes
  `discussions/FORK.json` and prints `opened FORK for ADDRESS`. A step that fails after the tab exists says what it
  leaves behind, as a session to close in a pane it names.

### The GitHub sync

`coduck gh sync` keeps a set of local issues equal to a set of issues on GitHub, in both directions; [The GitHub
sync](sync.md) explains it and its words. A sync config, a TOML file registered under a name, says which local
issues, those of a product in CoDuck, those on the board of a project there or the Markdown files that a pattern
matches, are synced with the issues of which repository or GitHub Project, and how. The schema of a sync config
ships in the package as `stored/syncconfig/1/syncconfig.schema.json`. Every request to GitHub is one that `gh api`
carries, with the login you gave gh, and CoDuck holds no credential; the server has no part in the sync and no
route for it.

What the sync keeps is in `gh-sync/` of CoDuck's [state folder](#where-the-state-folder-is), by default
`~/.local/state/coduck/gh-sync/`, in no state repository, backup or migration: the database `sync.db`, each sync
config as it was registered in `configs/NAME.toml`, `lock`, which one sync run holds at a time, and `open/NAME/`,
the folder of open items of each sync config.

A command of `coduck gh sync` exits 0 when it did what was asked, 1 when it was refused, with the reason on
standard error, and 2 when it was not typed as a command; `coduck gh sync run` and `coduck gh sync status` exit 3
when they did what was asked and something is left, `coduck gh sync run` exits 1, after its report, where it could
not finish a step that an earlier sync run left open, and `coduck gh sync watch` exits 130 when it is interrupted,
as `coduck gh sync run` does when it is interrupted at its question. A command that asks GitHub something is
refused where gh has no login for GitHub, which gh says by ending with 4 without an answer, in the words `gh is
not logged in to GitHub, so it asked GitHub nothing: log in with gh auth login, and run this command again`; that
is no failure that goes away, as a gh that did not reach GitHub is, so no request is sent again for it and a sync
run ends where it meets it, its step left open. A sync run that loses the login after it began prints no report,
with `-j` no document either: what it wrote until then is in the sync log, which `coduck gh sync log NAME` prints,
and since it has no end, `list` and `show` still give the sync run before it as the last one. Each command that
prints what it found takes `-j`, and then prints one JSON document in the place of its text, whose `format` is 1,
but for `coduck gh sync watch -j`, which prints one JSON object on a line; a time in it is written as
`2026-12-15T16:03:35+00:00`.

`gh sync list`, `gh sync show`, `gh sync status`, `gh sync diff` and `gh sync log` only read, and work while a sync
run goes. `gh sync new`, `gh sync retire`, `gh sync take` and `gh sync retry` write the database, each in one
transaction: while another process holds a write of the database open, as a sync run does at each of its steps, the
command waits, and where that write does not end within 30 seconds it is refused with nothing written, in the words
`another process is writing the database of the GitHub sync, ...; nothing was written, so run this command again`.
The registration that `gh sync setup` makes after the last yes is the same write as that of `new`. `setup` has
written the file by then, so its refusal ends in other words: `...; the sync config is not registered: it is in
FILE, and coduck gh sync new NAME FILE registers it`.

#### `coduck gh sync setup`

`coduck gh sync setup` builds a sync config by questions at a terminal and registers it; it takes no argument, and
[Setting a sync config up by questions](sync.md#setting-a-sync-config-up-by-questions) shows a whole run. Where its
standard input is no terminal it is refused, before it reads either side, with `coduck gh sync setup asks its
questions at a terminal, and its standard input is none; write the sync config as a TOML file and register it with
coduck gh sync new NAME FILE, as coduck docs sync says`.

Each question is printed on lines of its own, a question with options with one numbered line for each, and answered
at the prompt `> `. An option is chosen by its number or by its words, and a product or a project also by its id or
the words of its name. The return key takes the default, which a question with options marks with `default` and any
other question shows in brackets; a question without one is asked again. An answer that cannot be used is not
taken: `setup` says why, in the words of the check that refused it, and asks again. The questions come in this
order, each left out where the answers so far settled it:

- `Where do you start?`, from GitHub or from this machine, with no default. From GitHub the side of GitHub is asked
  first and the local side second, and from this machine the other way round; the same answers give the same sync
  config, byte for byte.
- On GitHub: `Which repository or GitHub Project? gh runs as LOGIN.` for a user who starts from GitHub and, with `on
  GitHub` after `Project`, for files; `Which repository on GitHub?` after a product; `Which GitHub Project?` after a
  project. A repository is typed as `OWNER/NAME` and a GitHub Project as `orgs/NAME/projects/NUMBER` or
  `users/NAME/projects/NUMBER`. For a repository `setup` shows whether it is private or public, how many issues it
  holds, as `3 issues, counting closed ones`, since a sync brings the closed issues of a repository along, what the
  login of gh may do there, its issue statuses, and its labels by their names, as `Labels: bug, docs, search.`: the
  first ten, and after them `and N more`, or `and more` where the repository has more than a hundred. The number of
  issues comes from one search of GitHub and the labels from the first page of their list: `setup` reads no issue
  for either, so the question takes as long for a repository of any size, and a label that no issue carries is
  shown too. A repository is not taken
  where gh cannot read it, where its issues are turned off, and where that login may neither push to it nor triage
  its issues. For a GitHub Project it shows the title, the number of its issues by repository, and how many pull
  requests, drafts and items that the login may not see it leaves out; it is not taken where gh cannot read it or
  that login may not change it. Where the answers of GitHub name the scopes of the login and `project` is none of
  them, `setup` asks GitHub nothing about the GitHub Project: it says so in the sentence that `new` refuses such a
  sync config with, which names `gh auth refresh -s project`, and asks again.
- On this machine: `Where do its issues go on this machine?` after a repository or a GitHub Project, with a product
  or a project in CoDuck as the default and a folder of Markdown files as the other option, or `Where are the local
  issues?` for a user who starts here, with a product in CoDuck as the default. Where CoDuck holds no product here,
  or its state repository cannot be read, the question is left out, `setup` says so, and the local side is a folder
  of files. `Which product?` lists the products with the numbers of their issues, and `Which project?` the open
  projects with the numbers of the issues on their boards and `a new project`, for which it asks `Title of the new
  project?`, by default the title of the GitHub Project, and `Which product is the new project about?`. `Which
  files?` takes a folder, whose pattern is then `FOLDER/*.md`, or a pattern with a wildcard, written into the sync
  config as typed; the folder that the pattern starts from must exist. After the answer `setup` shows the states and
  the labels in use with the number of issues that hold each, and for files how many files the pattern matches, how
  many of them are issue files, and each that is none with what is wrong with it. A state word of the files that is
  none of the seven states counts there as one the sync config knows: which issue status it means is asked further
  on, and with no row for it its files are no issue files.
- Where a new issue is made: for a project sync `In which repository is a twin made for an issue that starts here?`,
  with the repositories that hold issues of the GitHub Project, the one with most of them first and the default, and
  `another repository`, which is typed, there or at the question that follows, and shown as a repository is, without
  its issues, which are in no sync set; for files `Where is the file of a new issue made?`, by default
  `FOLDER/{number}-{slug}.md` in the folder of the pattern, and for a project sync for files `Into which folder is a
  file moved when its twin is taken out of the GitHub Project?`, by default `FOLDER/archive`.
- `Which issues?`, with `of PRODUCT` for a product in CoDuck: `all of them`, the default, or `a part of them`. A
  part is set by `Which filter do you set?`, with the filter of both sides, the local filter, the GitHub filter and
  `no more filters`, the default. Above that question, the first time it is asked, a line each says what the three
  are: the filter of both sides passes an issue by its values on either side and is written with the local
  values, the local filter narrows the side of this machine alone, and the GitHub filter narrows the side of
  GitHub alone and is written with the values of GitHub. A filter is set one sync attribute at a time: `What must
  an issue hold to pass it?` names the sync attributes that the filter can name and this version syncs, and for the
  GitHub filter `author`; for `labels`, `assignees` and `projects` it asks whether an issue must hold all of the
  values or any one
  of them, any one being the default, and then for the values, separated by commas. The state of the GitHub filter
  holds issue statuses, not local states, so there it asks `Which issue statuses?` and names those of the
  repository, or, for a repository without issue statuses, says what `Done`, `Not planned` and `Todo` stand for
  there; a name that is none of them, as a local state, is asked for again. For issues in CoDuck it prints how
  many issues in `inbox` or `proposed` the default filter keeps local, for all issues and for a part alike, unless
  the local filter names a state, which sets the default filter aside. For a part these are the issues in `inbox`
  or `proposed` that the filters pass, so that with the issues in the sync set they add up to the issues the
  filters pass. After the filters it prints how many issues of each side are in the sync set: of the local
  issues, and for a product sync of the issues of the repository, as `2 of the 143 issues of acme/work are in the
  sync set`. For that it asks GitHub for the issues that the filters so far can pass, as a look of that sync config
  does (see [`coduck gh sync plan`](#coduck-gh-sync-plan)), and counts those that pass them; the number of all
  issues is the one it showed at the question of the repository. The issues of a GitHub Project are not counted
  there.
- `What is synced?`: `everything this version syncs`, the default, or `a choice`, which asks for the sync
  attributes that are synced, nothing for all of them and `none` for none, and for those that are left out.
- Which values mean the same, where `state` is synced. Where every issue status has a counterpart in the built-in
  table of states and every state word of the files is one of the seven states, it prints `States: the built-in
  table fits the issue statuses of this repository.`, or `of both repositories`, and asks nothing; for a repository
  without issue statuses it prints `States: this repository has no issue statuses, so a state goes by open and
  closed.`. For each other issue status it asks `The issue status "NAME" of OWNER/NAME has no counterpart among the
  local states. Which state means the same?`, with `none: it stays without a counterpart` as the default. A state
  writes a row of `sync.value_mappings.state` by which that issue status arrives as that state and every other value
  is carried as before: for a state that is the first of its row of the built-in table, that row with the issue
  status after its own, as `local = ["todo", "paused"]` with `github = ["Todo", "Blocked"]`; for `paused`, which
  stands behind `todo` in its row, a row of its own, by which `paused` is written as that issue status from then on.
  For each state word of the files that is none of the seven states it asks `The state "WORD" of your files has no
  counterpart on GitHub. Which issue status means the same?` and offers the issue statuses of the repository, or,
  where it has none, those of the built-in table, each with what an issue is there: open, closed as completed or
  closed as not planned. This question has no default, since a word without a row is no state the sync config knows,
  and the files in that state are no issue files. An issue status writes the row `local = "WORD"` with `github =
  "NAME"`, as a user writes it by hand, which takes that issue status out of its row of the built-in table; the last
  option, `none: files in this state are no issue files, and the sync leaves them out`, writes none. After each row
  `setup` says in a line that starts with `So` what the row changed: what is written as what, what arrives as what,
  and what has no counterpart any more.
- `More settings? [no]`. After a yes: `since`; `text_merge`; `poll_interval`; for CoDuck `username`, above whose
  question a line says the name that the login stands for, `Your name in CoDuck is NAME.`; for a product
  sync for CoDuck the product that a new local issue gets; for a product sync the repository in which a new twin is
  made; and rows of an attribute value mapping, each by its sync attribute, its local value and its value on
  GitHub, until an empty answer. The return key leaves a setting out of the sync config, and a typed value writes
  it, also where it is the value that the setting has when it is left out. Several values are separated by
  commas; a value that holds a comma, and a list of one value, is typed as TOML writes it, as `["a, b"]`.
- `Name of the sync config?`, by default the words of the local side, the product, the project or the folder,
  where no sync config has that name; and `In which file is it kept?`, by default `NAME.toml` in the folder
  `setup` runs in. Where a sync config has the name that would be the default, the question shows none, and a line
  above it says why: `A sync config NAME is registered already.`, or that it was registered and is retired. A name
  that is taken, and a path at which something is there, is not taken.

`setup` then prints the sync config, each line after two blanks, between two empty lines, and runs the checks of
[`coduck gh sync new`](#coduck-gh-sync-new) on it: a sync config that `new` would refuse is refused here in the same
words, with exit 1 and nothing written. It reads both sides as `coduck gh sync plan` does and prints the lines that
a plan ends with: how many issues a first sync run would create on each side, the links to look at those issues
first, the files that are no issue files, and the open items it would leave, as a conflict in a pair that `twin`
fields make; where that plan cannot be made just then, as where gh does not reach
GitHub, it says so in a line and goes on. For a local project that it is about to make, whose board no look can
read, it prints in their place that the board starts empty, so that a first sync run would create no issue on GitHub
and a local issue for each issue of the GitHub Project that the filters pass. Where the repository in which twins
are made is public it asks `The repository OWNER/NAME is public: anyone can read everything that is synced there. Go
on? [no]`, and last `Register it? [yes]`. Up to the yes to that last question it writes nothing: not to GitHub, not
to the state repository, no file, and no sync config. After it, in this order, it makes the local project the user
asked for, open and about the product named, under the name of the command user as `coduck project new` makes one,
and prints `created project NAME, open`; writes the file, which it never writes over, and prints `wrote FILE`; and
runs the checks of `new` once more and registers the sync config with the bytes of that file, printing `registered
sync config NAME: LOCAL with GITHUB` and no plan again. Where a file came to be at the path since its question,
`setup` is refused with `the sync config cannot be written to FILE: File exists; nothing was registered`. Where the
checks refuse the sync config then, or the repository in which twins are made turned public since they first ran,
the file stays, and the refusal names `coduck gh sync new NAME FILE` as what registers it once that is mended. A no
to either of the last two questions prints `Nothing was registered, and nothing was written.` and ends with 0. An
end of the input or an interrupt at any question ends with 1 and `coduck gh sync setup was stopped before its last
question was answered with yes, so nothing was registered and nothing was written`.

The text of the sync config is a function of its data alone: `format`, then the table of the local side and the
table of the side of GitHub, each followed by its filter, then `[sync]`, the rows of the attribute value mappings,
and the filter of both sides, every key in the order the schema names it. `setup` makes no product, no repository
and no GitHub Project. It needs gh on the PATH, reads the screen names where it reads CoDuck, and sends GitHub only
requests that read: those of a registration, those of a plan, and those that read a GitHub Project and its items.

#### `coduck gh sync new`

`coduck gh sync new [-r OLD] [-y] NAME FILE` registers the sync config in FILE under NAME, a name of the letters a
to z, digits and single hyphens, at most 40 characters. It writes nothing to either side: no issue, no file and
nothing on GitHub. It prints `registered sync config NAME: LOCAL with GITHUB`, LOCAL being `product PRODUCT in
REPOSITORY` or `project PROJECT in REPOSITORY`, with the state repository, or `files PATTERN`, and GITHUB the
repository or the GitHub Project; with `-r OLD` the line of
the sync config it retired; and then what a first sync run would do, as `coduck gh sync plan NAME` prints it, with
the same links. Where that plan cannot be made just then, as where gh does not reach GitHub at that moment, it
prints `the plan of a first sync run cannot be made now: WHY; coduck gh sync plan NAME prints it` in its place and
ends with 0 all the same, since the sync config is registered. It needs gh on the PATH.

It is refused, with exit 1 and nothing registered, where one of these does not hold, checked in this order, those
that ask GitHub nothing first:

- NAME has the form of a name, and FILE can be read and is text in UTF-8;
- FILE is a sync config: TOML that fits the schema; within one attribute value mapping a value stands in one row
  only, on each side; for CoDuck every local value of a row of `state` is one of the seven states; a path that
  `create_in` makes matches `glob`; a sync config for files does not name `comments` in `fields`; and it names no
  sync attribute that this version does not sync. The refusal names the key, as `product.github.repo`, or the line
  of an error in the TOML;
- no sync config has the name NAME, retired or not;
- with `-r OLD`, OLD is a sync config that is not retired, and it has no open step that a sync run can finish, as
  for `coduck gh sync retire`, in the same words;
- for CoDuck, the two screen names differ, and the product it names and the one a new local issue gets are products
  of the current state repository, each by its full name, or the project it names is a project there whose file
  can be read; for files, the folder that the pattern starts from exists, the path of `glob` up to its first
  wildcard;
- no other sync config of the same local issue store, not retired and not OLD, maps a value of the same sync
  attribute to another value. In that check the built-in table of states, and the same string for a label, an
  assignee and a milestone, count as a part of the attribute value mapping of every sync config: what one leaves to
  them clashes with a row of the other that maps the value otherwise;
- gh reads the login it runs as. For a project sync that login has the scope `project`, where the answers of
  GitHub name its scopes, gh reads the GitHub Project, and GitHub says that the login may change it; and gh reads
  each GitHub Project that the GitHub filter names;
- for CoDuck, where the sync config syncs `assignees`: in no other sync config of the same state repository that
  syncs them, not retired and not OLD, the reviewer's name stands for another login. That login is `username`
  under `github`, or the login gh runs as where the sync config names none, unless a row of
  `sync.value_mappings.assignees` names the reviewer's name. The refusal names the other sync config and the two
  logins;
- gh reads the repository the sync config names and the one in which it creates twins; each has issues, and the
  login gh runs as may push there or triage its issues;
- every value that a `state` of the GitHub filter names is an issue status of the repository the sync config
  names, for a project sync the one it creates twins in, by its name, also one that its owner made:
  `product.github.filters.state names the issue status VALUE, which the repository REPOSITORY lacks; its issue
  statuses are ...`. Where that repository has no issue statuses, the values are the plain words `open` and
  `closed`, `closed` standing for an issue closed with whatever reason, and the name of an issue status of the
  built-in table, which stands for open or closed as it does in a row; any other value is refused, in words that
  say so;
- every issue status that a row of `sync.value_mappings.state` names is one of the repository the sync config
  names, for a project sync the one it creates twins in, where that repository has issue statuses;
- the repository in which it creates twins is private, or `-y` was given.

Once all hold, it keeps the issue statuses of the repository in the database, with the id of each one that a row
or the built-in table of states names, by which the sync knows that issue status from then on, and registers the
sync config: the bytes of FILE as `configs/NAME.toml`, and its digest, the SHA-256 of those bytes. With `-r OLD`
it then retires OLD, gives NAME the time up to which OLD had read the repository, and prints `retired sync config
OLD, from whose last read of GitHub NAME goes on`. That time holds for the lists that OLD asked GitHub for: where
the filters of NAME ask for others, the first look of NAME reads all that they can pass, and where they ask for the
same, what changed since.

A sync config for CoDuck belongs to the state repository that is current when it is registered. A sync config for
files reads and writes no state repository, whichever one is current, and none need exist.

#### `coduck gh sync list`

`coduck gh sync list [-j] [ISSUE]` prints every sync config of the machine, by name, a line each, in columns:
its name; `product sync` or `project sync`; its local side, `product PRODUCT in REPOSITORY`, `project PROJECT in
REPOSITORY` or `files PATTERN`; the repository on GitHub, or the GitHub Project; `never run`, or `last run TIME` with
the time its last sync run ended; `no open items`,
`1 open item` or `N open items`; and `retired` for one that is retired. With no sync config it prints nothing.

With `-j`: `format`, and `configs`, a list with for each sync config its `name`, its `kind` (`product` or
`project`), its `store` (`coduck` or `files`), `local` (the product, the project or the pattern), `github` (the
repository or the GitHub Project), `retired`, true or false, `registered`, the time it was registered, `last_run`,
the time its last sync run ended or null, and `open_items`, a number.

A sync config whose file in `configs/` is gone, cannot be read or no longer has the digest it was registered with
is a problem of that sync config alone. It is listed with what is wrong in the place of its local side, `its file
is gone`, `its file cannot be read: REASON` or `its file changed since it was registered`, and with nothing for its
repository; with `-j` its `local` and its `github` are null. Every other sync config is listed as ever, and the
command exits 0. One whose file this version cannot read as a sync config, as after a move to an older version,
says `its file is no sync config that this version reads`.

With ISSUE, the command prints only the sync configs that have that issue in one of their sets, each with the
names of those sets in a cell `in SET, SET` before `retired`, and with `-j` as `sets`, a list of those names. The
sets are the five that a sync run works with: `gh` and `local`, the two sync sets, the issues on GitHub and the
local issues that pass the filters of the sync config; `paired`, the local issues that have a twin of which one of
the two is in a sync set, which a sync run merges; `missing_remote`, the issues of `local` without a twin, which
get one; and `missing_local`, the issues of `gh` that no local issue of the local issue store names as its twin,
which get a local issue. They are named in that order.

- ISSUE written as `OWNER/NAME#N` is an issue on GitHub, which can be in `gh` and in `missing_local`. Anything else
  is a local issue, which can be in `local`, `paired` and `missing_remote`, and which each sync config reads in the
  words of its own local issue store: for files a path, and for CoDuck the name, the id or the words of an issue,
  as `coduck issue` takes one. An ISSUE that is none of them is refused, with exit 1, and so is an id or words
  that several issues have.
- The command sends no request. It reads the local side as it is, the pairs as the database holds them, and
  GitHub as a sync run last read it, through the attribute value mappings and the filters of each sync config. An
  issue on GitHub that no sync run has read is in no set.
- A sync config that is retired has no sets, since no sync run is made for it, and neither has one whose file
  cannot be read.
- A sync config for CoDuck is asked only where it belongs to the current state repository, whose issues the
  command reads. Where one is, the command also reads the screen names, and is refused while the two are equal: the
  reviewer's name stands for the login that the sync config names as `username`. Where none is, it reads no state
  repository and no name, as on a machine that syncs files alone, and looks a name of an issue up nowhere.

The command asks GitHub nothing, needs no gh, and works while a sync run goes.

#### `coduck gh sync show`

`coduck gh sync show [-j] NAME` prints one sync config as it was registered: the line `sync config NAME`, then
`digest: DIGEST`, `registered: TIME`, for CoDuck `state repository: REPOSITORY`, `replaces: OLD` where it took the
place of another, `retired` where it is, and `last run: never` or `last run: TIME, exit STATUS`; then an empty
line and the file it was registered from, byte for byte: the bytes whose SHA-256 is the digest above them, read
once. A name that is not registered is refused, and so is a sync config whose file in `configs/` is gone, cannot be
read or no longer has that digest, in words that name the file and, unless the sync config is retired, `coduck gh
sync new -r` as the way to register its file again, under a new name in its place.

With `-j`: `format`, `name`, `digest`, `registered`, `retired`, true or false, `replaces`, the sync config it took
the place of or null, `config`, the sync config as data, as its schema describes it, and `last_run`, null or its
`at`, the time it ended, and its `status`, the exit status it ended with. The command asks GitHub nothing, needs no
gh, reads no screen name, and works while a sync run goes.

#### `coduck gh sync plan`

`coduck gh sync plan [-j] NAME` prints what a sync run of the sync config NAME would do, and writes nothing: not to
GitHub, not locally, and not to the database of the sync or its sync log. It reads both sides, the local issues as
they are and of GitHub the issues of the repository that the filters of the sync config can pass and that changed
since the sync config last read them, or for a project sync the items of the GitHub Project, with each twin that
these lists cannot hold read by its number.

**What a look of a product sync asks GitHub for.** Every look, the first and every later one, sends what the
GitHub filter and the filter of both sides can pass in the parameters that GitHub's list of issues takes, and the
sync applies the filters itself to what comes back: the lists never lack an issue that the filters pass, and may
hold more.

- `labels`: GitHub gives the issues that hold every label named, in any case. `all` of the labels of a filter is
  one list and `any` a list for each label. The GitHub filter holds the names of GitHub; a label of the filter of
  both sides is sent as the one label on GitHub that its attribute value mapping counts as the same, and the
  labels of that filter are not sent where one of them has several counterparts or none.
- `milestone`: GitHub takes one, by its number, so each title is a list, with the number the repository has for
  it; a title that it lacks passes no issue. Where both filters name milestones, the titles of both are sent.
- `assignee`: GitHub takes one login. `any` of several is a list for each, and of `all` the first is sent. The
  reviewer's name in the filter of both sides goes as the login it stands for.
- `creator`, for `author` of the GitHub filter: a list for each login.
- `state`: `open` where every state that a filter passes is one of an open issue, `closed` where every one is
  one of a closed issue, and else `all`; also `all` until the sync holds the issue statuses of the repository,
  which it does once the sync config is registered.
- `since`: the later of the time up to which the sync config read these lists, one minute before the newest
  change that its last look listed, and the start of the day `since` of the sync config, in UTC. A look that
  read several lists takes the seconds that reading them all took off that time as well, since it reads them one
  after another: an issue that got the label of the first list while a later one was read is then listed by the
  next look.
- Only one of labels, milestone, assignees and author is split into several lists: the first of them, in that
  order, that names several values, and ten at most. Any other that names several is not sent. The lists are
  united, an issue once.
- The time a sync config read up to belongs to what its lists were asked with. Where that becomes another, as
  with a milestone that the repository has since, and for a sync config that takes the place of another with
  other filters, the look starts from no time and reads everything that it asks for.

An issue that passes what was sent no more, as a twin that lost its label or was closed, is in no such list. So a
look that sent more than a time also asks GitHub for the update time of every issue of the repository that the
database of the sync holds and that its lists lack, a hundred in one request, and reads by its number each one
whose update time is another, that GitHub knows no more, or that is in another repository now; what that read
finds is treated as for any twin that moved, was deleted or cannot be read. A sync config that sends nothing but
a time reads the whole list of the repository at its first look and what changed since at every later one, and
asks for no update times.

`plan` prints:

- a first line, `sync config NAME: N issues on GitHub and M local issues in its sync sets, P pairs`;
- every step a sync run would take, a line each, in the order it would take them: `take the pair` for a pair that
  a `twin` field makes and the sync has not seen, `take the new path` for a file that was renamed, `drop the pair`
  for a pair whose local issue is gone or names its twin no more, `create on GitHub LOCAL in REPOSITORY`, `create
  locally GITHUB in PRODUCT`, or for files in the path of the new file, `follow the twin` for a twin that moved
  to another repository, `write to GitHub` and `write locally` with the local issue, the twin, and the sync
  attribute with its value before and after, a text as the number of its lines, for a project sync `put into` and
  `take out of` with the project, the local issue and its twin, and `move to` with the path a file is moved to,
  and for the comments `post to GitHub` with the id of the message, `bring in` with the address of the comment,
  and `take the edit` with both;
- `A sync run would create N issues on GitHub and M issues locally.`, or `A sync run would write nothing to either
  side.`, and where it holds a step of the comments, `It would post N messages to GitHub and bring in M comments.`;
- where it would create issues, `To look at them first:` and a link for each side that they would be created from.
  For issues in CoDuck that is the Issues list of the page at `http://localhost:8090`, with `product=` or
  `project=`, a `label=` for each label that the filters ask all of, and `state=all`; the list leaves out the inbox
  and knows nothing of a twin, so the next line says how many issues it shows that a sync run would not create. For
  issues on GitHub it is the list of the repository's issues with a search text: `is:issue`, the labels of the
  filter of both sides and of the GitHub filter, and its author and its milestone where it names one; for a project
  sync it is the page of the GitHub Project. Files have no link;
- a line `not an issue file: PATH: PROBLEM` for each file under the pattern that is no issue file;
- `A sync run would leave N open items:` and the open items that a sync run would leave, a line each as the report
  of a sync run prints one, `MARK LOCAL GITHUB ATTRIBUTE`, with `-` where it has no sync attribute: `C` for a
  conflict, `W` for a merged text that waits, `F` for a failure that stays, `G` for a twin that is gone, `H` for a
  paired file that is no issue file and `T` for a twin that is named twice. A conflict and a text that waits are
  no steps, so without these lines a plan would say of them only that a sync run writes nothing;
- how many creates on GitHub are left for a later sync run, where the limit of an hour leaves any.

With `-j`: `format`; `config`; `sets`, with `gh`, `local`, `paired`, `missing_remote` and `missing_local`, each a
list of issues, a local issue as `local` and an issue on GitHub as `github`, and one of `paired` with both; `steps`,
a list with for each step its `step` (`found`, `renamed`, `drop`, `follow`, `create-github`, `create-local`,
`write-github`, `write-local`, `put-in`, `take-out`, `move`, `post`, `receive` or `edit-message`), `local`,
`github`, `attribute`, `from`, `to` and `where`; `links`, with `local` and `github`, each an address or null, and
`shown_too_many`; `not_issue_files`, each with `path`, `problem` and `github`; `open_items`, each with `kind`,
`local`, `github`, `attribute` and `since`, as in the report of a sync run, with `since` null; and `creates_left`.
A text in `from` and `to` is `{"lines": N, "digest": SHA-256}`, and a set a sorted list. An issue status is its
name, as `Todo`, as the lines print it, and not the id by which the sync knows it.

It ends with 0 also where it lists open items. It is refused as `coduck gh sync run` is, but that it takes no lock:
it works while a sync run goes. It needs gh on the PATH.

#### `coduck gh sync run`

`coduck gh sync run [-j] [-y] NAME` makes one sync run of the sync config NAME, and ends with 0 where nothing is
left and with 3 where something is.

It first finishes what an earlier sync run of NAME began and did not complete: a twin that was created is given
its `twin` field and its pair, a create in doubt is looked up among the issues the login created since, once its
step is 15 seconds old, a write that was begun is ended, so that its pair is merged again, and a post in doubt is
looked up among the comments the login wrote on the twin since, after the same wait. Finishing writes a `twin`
field and commits a pair, or writes the address of its comment into a message, and nothing else: what a twin
differs in, as its state, is a write of the plan, and so is the post of a message that GitHub holds no comment of.
For a project sync it also puts a new twin into the GitHub Project and takes a step of the project that was begun
and not made, as "A project sync" says. The twin of a create is taken as GitHub holds it now, one that moved at its
new place; where it cannot be read, or its local issue cannot, the step stays open, and a twin that was deleted
ends it. Each entry that finishes a step holds this sync run. Then it reads both sides and works out its plan, as
`plan` prints it.

- Without `-y`, at a terminal, it prints the plan and asks `Write this? [y/N]`. After `y` or `yes` it carries the
  plan out, in one round, and writes no more than the plan showed: an issue that changed on either side after the
  plan was made is skipped and named. After any other answer it writes nothing and ends with 3. An interrupt at
  the question, as Ctrl-C, ends it with 130: it ends the line of the question, prints `coduck: coduck gh sync run
  was interrupted at its question, so nothing of its plan was written` on standard error, with no traceback, and
  writes nothing of the plan; with `-j` standard output stays empty. A sync run that finished a step of an
  earlier one before it asked keeps 130 as the status it ended with.
- Where standard input is no terminal, it prints the plan, writes nothing and ends with 3.
- A plan that holds no write to either side is carried out without a question: the pairs cache is brought in line
  with the `twin` fields.
- With `-y` it prints no plan and asks nothing, and goes round: after a round that wrote it reads both sides again
  and carries out what is left, three rounds at most.
- The database keeps the time of the first sync run of a sync config that the user agreed to, by which what
  writes without asking knows that its first creates were agreed to. A sync run that was given `-y`, as one whose
  question was answered with yes, is that agreement, also where its plan held nothing to write; a sync run
  without `-y` whose plan holds no write asks nothing and is none.

Carrying a plan out, it sends one request at a time, with a second after each write to GitHub. It creates a twin
in the repository the sync config creates in, open, and then writes its issue status by a request of its own; it
writes a twin that exists where it is, by its number. Labels and assignees go as additions and removals, and a
milestone by its number; a login that GitHub cannot assign and a milestone that the repository lacks are never sent
(see "Assignees and milestone"). Before a write to a twin it reads the twin again by its number, with the tag of its
last read, and merges the pair again where the twin changed; after a yes at a terminal it reads the twin of every
pair that the plan holds a step of, also of one it writes locally alone, and skips the pair where the twin changed.
A twin that GitHub answers at another place at the write moved since that read: the step fails, no failure is kept
to wait for, and the next sync run follows the twin. An issue status reaches such a twin, since GitHub takes it
wherever the issue is: its step is done where the twin holds the issue status at its new place, and the twin is
followed all the same, with `-y` by the next round. It compares every answer of GitHub with what it sent, and what
the local issue reads back with what it wrote: a step that holds another value after has failed, but for a post,
which is done all the same. A text that both sides changed is merged by lines and written to each side that holds
another text, and the sync log marks it, `merged`, once it is written. A request that fails in a way that goes away
is sent three times at most, and a write that got no answer stays open: a later round takes it up where it writes
the same value still, and the next sync run ends it otherwise. A write that GitHub refuses has failed for good and
is not sent again until either side changes or `coduck gh sync retry` asks for it; a local issue that cannot be
created has failed in that sync run alone and is planned again by the next. It reads the `twin` field again before
each pair and each create, and skips an issue whose field changed. It creates 400 issues on GitHub in an hour at
most, over every sync config, and leaves the rest for a later sync run; a create that got no answer and cannot be
looked up ends the creates and the rounds of the sync run. A conflict or a failure does not stop it. After the
pairs, a project sync puts issues into its project and takes them out, as "A project sync" says, and last the sync
run carries the comments, as [Comments in a sync run](#comments-in-a-sync-run) says.

The names of labels and the logins of assignees are compared without regard to case, as GitHub knows them, in the
merge, in the filters, and where an answer of GitHub is compared with what was sent: a label `Kind-Docs` that GitHub
attaches as the `kind-docs` of the repository is the label that was sent, and so is one that an earlier sync run
sent before it was cut off. Nothing is written for a difference of case alone, and each side keeps its own spelling.

A twin that was transferred into the repository of the sync config is in the list of that repository under an
address that no `twin` field names. A look knows it again by the node id that the database keeps for the address
the field names, with no request, also where its local issue is in no sync set and its twin is read by its number
no more: the plan holds `follow the twin` for it and no create of a local issue, and once the field followed, the
address it left is taken out of the database. Where the database holds no such address, as after it was lost, the
issue reads as one without a local issue.

It then prints its report, made from the sync log: `sync run N of NAME`, a line for each issue created, each sync
attribute written to GitHub (`pushed`) and locally (`pulled`), each message posted and each comment brought in,
each edit of a comment taken into its message, each conflict that arose, each value that stays local because
GitHub cannot take it (`stays local`, see "Assignees and milestone"), each pair found, followed to another
repository, renamed, dropped or left, each issue skipped and each step that failed or stayed open, the files that
are no issue files, the open items under their count, each as its line of `STATUS`, then `folder: PATH`, the
folder of open items that the sync run wrote, also where no open item is left, the creates left, and
`Nothing is left.` or `Something is left: this sync run ends with 3.` A step that an earlier sync run began and
this one finished is in this report, where it is done; one that this sync run found had never happened is no
failure of it. The N of the first line is the number of the sync run on the machine: sync runs, and the steps of
the sync log, are numbered over all sync configs of the machine, so the first sync run of a sync config need not be
number 1.

With `-j` it prints one document. Where it printed its plan and wrote nothing, that is the document of `plan -j`.
Else it is the report: `format`, `config`, `run`, `status`, `pushed` and `pulled`, each with `local`, `github`,
`attribute`, `from` and `to`; `created`, with `local` and `github`, each a list with `local`, `github` and `where`;
`posted`, `received` and `edited`, the edits of comments taken into their messages, each with `local`, `github`,
`comment` and `message`; `conflicts`, with `local`, `github` and `attribute`; `stays_local`, with `local`,
`github`, `attribute` and `value`, the values that stay local, a list for `assignees` and the title for
`milestone`; `left` and `edits`, with `local` and `github`; `moved`, with `local`, `from` and `to`; `renamed`,
with `from`, `to` and `github`; `dropped`, with `local`, `github` and `why`; `skipped`, with `local` and `why`;
`not_issue_files`; `open_items`, each with `kind`, `local`, `github`, `attribute` and `since`; `failures`, with
`local`, `github`, `attribute`, `step` and `answer`, and for a post that failed `message`, the id of its message,
which its line of the text names after the sync attribute, as `message 5be07d21`; `creates_left`; and `folder`.
At a terminal the plan and the question go to standard error then. An issue status in `from` and `to` of `pushed`
is its name.

It ends with 3 where an open item remains, also while there is nothing to write; where its plan holds a write and
was not carried out; where a step failed or stayed open; where an issue was skipped; and where creates are left. It
is refused, with exit 1: for a sync config for CoDuck while another state repository is the current one, before
anything else; while another sync run goes on this machine; where the product or the project that the sync config
names is gone, or for files the folder that the pattern starts from; where gh cannot reach GitHub, the repository
or a GitHub Project that the sync config names; and for a sync config that is retired or not registered. It needs
gh on the PATH.

It ends with 1 as well, after its report, where it could not finish a step that an earlier sync run left open, since
its lookup on GitHub failed: as a create without an answer, where gh cannot list the issues its login created, to see
whether GitHub made the twin. It writes an entry of its own for that step, which stays open, with what GitHub
answered, unless the last entry of the step says the same already, as after a sync run that failed alike; its report
holds the step in `failures` and as a line `failed`, its `status` is 1, and its last line is `A step that an earlier
sync run left open could not be finished: this sync run ends with 1.` Over a create that it could not look up it plans
nothing, so that report holds the open items as the sync run before left them: it keeps them and every choice of
`take` that waits as they are, and writes the folder of open items anew from them. A post in doubt whose comments gh
cannot read, and a step of the project whose lookup gets no answer, are such steps too: the sync run carries out its
plan over them, and ends with 1 while the step is open still, so not where its plan took a step of the project up
again and finished it.

#### `coduck gh sync watch`

`coduck gh sync watch [-j] NAME` runs until it is stopped and makes a sync run of the sync config NAME, one for
issues in CoDuck, whenever something changed. It needs gh on the PATH, and reads the screen names as `run` does.

A sync run starts:

- as the watch starts;
- for a change of a local issue that the sync config syncs, made under another name than `gh-sync`, the name the
  sync writes under: an issue that the last plan of the watch had in the sync set of the sync config or among the
  pairs it merges, or one that is in the sync set of the sync config after the change. A comment on such an issue
  is a change of it. A change of any other issue starts none, also where that issue has a twin, as one that only
  another sync config of the state repository syncs. The watch reads the changes as `coduck watch` does, within a
  quarter of a second of one that CoDuck made and within three seconds of one made by hand;
- for a project sync, for a change of the file of its project, as putting an issue onto its board or taking one off
  it is;
- at a poll: `poll_interval` seconds of the sync config after the last sync run of the watch ended;
- when a choice for an open item of one of those issues was recorded since the last sync run of the watch started,
  as `take` and `retry` record one.

Each sync run is one of `run -y`: it finishes what an earlier one left open, writes without asking, and goes round
for three rounds at most. It differs in three things. It waits while another sync run holds the lock, where `run`
is refused, and takes its sync config as it is once it holds the lock, so that one retired meanwhile gets no sync
run. While no sync run of the sync config was agreed to, at the question of `run` or with its `-y`, it carries out
its plan without the creates on either side, and the watch says so once as it starts, on standard error: `coduck:
no sync run of the sync config NAME was agreed to yet, so coduck gh sync watch creates no issue on either side; run
coduck gh sync run NAME and answer its question with yes, or run coduck gh sync run -y NAME`. A sync run that was
given `-y` is that agreement also where its plan held nothing to write; one without `-y` whose plan holds no write
asks nothing and is none. A sync run of the watch that held a create back ends with 3, the exit
status that `show` gives for it, and an agreement that comes while the watch goes holds from its next sync run on.
And it prints no report.

On standard output the watch prints, for each step of a sync run, one line once the step ended, the line of `log`
for the entry that says `done` or `failed`; and after each sync run one line for each open item that it left and
that was not open before it: `open item`, the kind, the local issue, the twin and the sync attribute, two blanks
between them and without those that are none. With `-j` it prints each entry of the sync log that a sync run
writes, once it is committed, as one JSON object on a line: `config`, and then the fields of an entry of `log -j`;
and no line for an open item.

An open item does not end the watch, and a sync run that ends with 3 does not. The watch ends with 130 on an
interrupt. It ends with 1, with the reason on standard error, where a sync run of it is refused for another reason
than a gh that got no answer from GitHub: gh is not on the PATH any more, which the watch looks at before each sync
run; gh has no login for GitHub, which is said in the words that name `gh auth login` and is not waited out;
GitHub refuses gh the repository or the GitHub Project, or, where an earlier sync run left a create without
an answer, the list of the issues that its login created; the product or the project that the sync config names
is gone; the sync config is retired; and where its standard output was closed, which it finds between two sync
runs, or at a line it prints during one, and then it ends once that sync run has ended. Where gh got no answer,
as a gh that is off the network, it prints `coduck: gh cannot reach GitHub: WORDS;
coduck gh sync watch goes on at its next poll` on standard error, once until a sync run went through again, and
starts no sync run before that poll, also not for a change of an issue or a choice. Where it is the list of the
issues that its login created which got no answer, the line holds the words that `run` is refused with then, before
`; coduck gh sync watch goes on at its next poll`, and the sync run of a later poll finishes that create.

The watch works on the state repository that was current when it started, as every command does. It is refused
at once, with exit 1, for a sync config for files, in words that say to run `run` at an interval or from a watcher
of the files; and for what `run` is refused for before it reaches GitHub: a name that is not registered, a sync
config that is retired, another state repository being the current one, and a product or a project that is gone.

#### `coduck gh sync status`

`coduck gh sync status [-j] NAME` prints what waits for you in the sync config NAME: the open items that its last
sync run left. An open item is something a sync run could not settle by itself and that you can. There are six
kinds, each with its mark:

- `C`, `conflict`: a sync attribute that both sides changed to different values, or that differs in a pair with no
  sync base;
- `W`, `waits`: a text that both sides changed and that merged by lines, with `text_merge = "confirm"`;
- `F`, `failure`: a write that GitHub or the local issue store refused, a twin that GitHub refused to create, a
  message of a mirrored thread that GitHub refused to take, under the sync attribute `comments`, or a twin that the
  login of gh may not read; a failure goes with its pair, so the sync run that drops a pair from the pairs cache,
  as after its `twin` field was emptied, leaves no open item of the failures kept for it;
- `G`, `gone`: a twin that was deleted;
- `H`, `not-issue-file`: a file that has a twin and is no issue file any more, or an issue in CoDuck with a twin
  that CoDuck cannot read;
- `T`, `named-twice`: an issue on GitHub that the `twin` fields of two or more local issues name, one item for each
  of those local issues.

It prints `sync config NAME: N open items`, or `1 open item`, or `no open items`; a line for each open item, in
columns: its mark, the local issue, its twin, the sync attribute, each a hyphen where there is none, for a post
that GitHub refused also `message ID`, the message that was refused, and `since
TIME`, the time it arose; `folder: PATH`, the folder of open items, or `folder: none: no sync run of NAME has
written one` where there is none, as for a sync config that never ran; and for each kind among them a line that
says how it is settled. It exits 3 while an open item remains, and 0 otherwise. A name that is not registered is
refused; a retired sync config prints what its last sync run left.

With `-j`: `format`, `config`, `folder`, the path of the folder of open items, or null where no sync run wrote
one, and `open_items`, a list with for each one its `kind`, `local`, `github`, `attribute` and `since`, in the order
the sync run left them; the open item of a post that GitHub refused also holds `message`, the id of its message.

The folder of open items is `open/NAME/` among the files of the sync. Every sync run of NAME writes it anew, whole,
at its end, but for one that printed its plan and wrote nothing: it is built beside its place and renamed into it,
so it never holds a part of one. It holds the file `STATUS`, a line for each open item and for each thing the sync
run did, as the mark, a blank, the local issue, a blank, the twin, a blank, and the sync attribute, with a hyphen
where there is none: the six marks above, and `M` for a text that merged by lines and was written, to both sides or
to the one that held another text, which has no line of its writes, `>` for a sync attribute written to GitHub, `<`
for one written locally, and `+` for an issue created. An issue that a project sync put into its project or took
out is a write of `projects`, with `>` for the GitHub Project and `<` for the board or the move of a file. The
lines stand pair by pair in the order of the local issues. For each pair with a `C`, a `W` or an `M` on its text
the folder holds a folder with `local.md`, `github.md`, `base.md` and `merged.md`: the local text, the text on
GitHub, the text of the sync base, empty for a pair that has none, and the merge by lines of the two over that
base, with git's markers around each clash. That folder is named by the name of an issue in CoDuck, and for a file
by its stem, a hyphen and the first 8 hex digits of the SHA-256 of its path.

The command asks GitHub nothing, needs no gh, reads no screen name, and works while a sync run goes.

#### `coduck gh sync diff`

`coduck gh sync diff [-j] ISSUE [ATTRIBUTE]` prints, for the pair of ISSUE, each sync attribute in which the local
issue and its twin differ, or ATTRIBUTE alone, whether it differs or not: first `LOCAL and GITHUB`, then for each
sync attribute its name and the lines `local`, `github` and `base`, with the local value, the value on GitHub and
the sync base, what each side held when the two were last equal. An issue status is printed by its name, a set by
its values, and no value as `none`; a sync base whose two halves read differently is printed as `X locally, Y on
GitHub`, and a sync attribute that has no sync base says so. For a text the three lines hold the number of lines
of each, and a line `merged` follows with the merge by lines of the two over the sync base, indented, with the
marks of git where the two sides clash. Where nothing differs it prints `LOCAL and GITHUB: no sync attribute
differs`.

Two values differ where they do not mean the same by the attribute value mappings of the sync configs of the local
issue store. The local issue is read as it is now, and its twin as the database holds it since the sync last read
it: the command sends no request. It maps by the rows of the sync configs alone: your own name, which stands for a
login in a sync run (see "Assignees and milestone"), is compared as the text it is, since the command reads no
screen name and does not ask which login gh runs as. So an issue that is assigned to you on both sides is listed
with its `assignees`, which a sync run holds equal.

With `-j`: `format`, `local`, `github`, and `attributes`, a list with for each one its `attribute`, the values
`local` and `github` in full, a set as a sorted list and an issue status by its name, as the text gives it, and
`base`, null or its `local` and its `github`; a text also holds `merged`, the merge by lines, and `clashes`, true or
false. A state with no issue status is `open`, or `closed` with its reason after a colon.

ISSUE names the local issue of the pair, here and for `take` and `retry`: a path, absolute or from the folder the
command runs in, names the file of a sync config for files, not retired, whose pattern matches it or whose archive
holds it; anything else names an issue of the current state repository as `coduck issue` does, in full, by its id
or by its words. The folder the command runs in is the one your shell names: where you reached it through a
symbolic link, a path from it is read under that link first, and where no sync config for files selects it there,
under the folder the link leads to, since the pattern of a sync config names its files with the path it was written
with; the path that a pattern selects is the one the command prints. A path that no sync config selects under
either is refused with both. A file that the sync configs of two local issue stores select is refused, with both.
The command is refused for an issue of which the sync holds no pair, for a twin that the sync has not read, and for
a local issue that cannot be read. It needs no gh, reads no screen name, and works while a sync run goes.

#### `coduck gh sync take`

`coduck gh sync take ISSUE ATTRIBUTE SIDE` settles an open item of one sync attribute of the pair of ISSUE, a
conflict or a merged text that waits, by recording which value the next sync run writes to both sides. SIDE is:

- `local` or `github`, the value of that side;
- `merged`, for a text that merged by lines and waits, the merge by lines, as the next sync run makes it of the two
  texts as they are then;
- the path of a file, for a text, which holds the text you made of the two, as a copy of the pair's `merged.md`
  that you mended: the folder of open items is written anew by every sync run, so mend a copy. It is read as UTF-8
  when the command runs and kept with the choice, as it is, so the file may be removed after. A file named `local`,
  `github` or `merged` is given with its folder, as `./merged`.

It prints `the next sync run writes the local ATTRIBUTE of LOCAL to GITHUB`, `the next sync run writes the
ATTRIBUTE of GITHUB to LOCAL`, or `the next sync run writes the merge by lines`, or `the text of FILE`, `to the
text of LOCAL and of GITHUB`. A later choice for the same sync attribute of the pair takes the place of the first.
The next sync run that merges the pair reads the choice where the merge would leave the open item, writes the
value to the side or sides that hold another, and drops the choice once both hold it. A choice whose write GitHub
or the local issue store refused stays with its failure, for `coduck gh sync retry`. A choice of `local` for a
milestone that the repository of the twin lacks stays as well: the sync runs keep the milestone back and leave no
open item for it, and the one that finds the milestone in the repository writes it. A choice that has nothing left
to settle at the end of a sync run is dropped and writes nothing: one whose open item is gone, since the two sides
came to hold the same, the pair left the sync sets, its twin is gone or its file is no issue file any more, so that
it never settles a later conflict that you did not see. The sync log names each with an entry `take`.

It is refused, with exit 1 and nothing recorded: where the last sync run left no conflict and no merged text that
waits for ATTRIBUTE of the pair; for `merged` where the two texts clash, with the path of the pair's `merged.md`,
to mend a copy of; for `merged` or a file where ATTRIBUTE is no text; for a file that cannot be read or is no text
in UTF-8; and for an issue of which the sync holds no pair. It only records: it writes neither side, asks GitHub
nothing, needs no gh, reads no screen name and takes no lock, so it also works while a sync run goes. It writes the
database, so it waits for the write of another process, as said above.

#### `coduck gh sync retry`

`coduck gh sync retry ISSUE [ATTRIBUTE]` makes the next sync run try again what failed for good for the pair of
ISSUE, or for ATTRIBUTE alone, and prints `the next sync run tries again what failed for LOCAL`, with the sync
attributes after a colon where the failures name any. A failure that stays, as a write that GitHub refused, is
otherwise tried again only once one of the two sides changes. A message of a mirrored thread that GitHub refused to
take is a failure of the sync attribute `comments`, and is posted again only after this command, with the messages
behind it. A step of the project of a project sync that failed is a failure of `projects`, and the next sync run of
that project sync takes it again; a sync run of another sync config leaves the try waiting. ISSUE may be a local
issue that has no pair yet, as one whose twin GitHub refused to create. It is
refused, with exit 1, where nothing failed for good for the pair, or for ATTRIBUTE. It only records and waits for
the write of another process, as `take` does, and the failure stays an open item until that sync run. A choice of
`take` for the same sync attribute stays, so a choice whose write was refused is sent again.

#### `coduck gh sync log`

`coduck gh sync log [-j] [-s TIME] NAME` prints the sync log of the sync config NAME, a line for each entry in the
order the entries were written, and with `-s TIME` those written at TIME or later; a time without an offset is read
in UTC, and a text that is no time is refused. A line holds the time, `run N`, `step N`, the step, what the entry
says of it, the local issue and the twin where the step has them, the sync attribute with its value before and
after, or for `stays-local` with the values that stay local, as `milestone: 2.0 stays local`, for a step of the
project of a project sync the project it changes or the path a file is moved to, and what GitHub answered where
the step failed, or why the entry left the step open. A step that writes nothing, as `conflict` and `merged`, holds
the sync attribute alone, as the report of a sync run prints a conflict, and with `-j` its `from` and `to` are null.
An entry of a post names its message in the place of the sync attribute, as `message 5be07d21`, and as
`message 5be07d21 as ADDRESS` once GitHub made the comment.

The sync log holds every step of every sync run of a sync config, and no entry of it is ever changed or removed. A
step is one entry or several that share its number: `begun`, written before a write to GitHub or to a local issue;
`answered`, for a create, with the number of the new twin, and for a post, with the address of the new comment;
and `done` or `failed`. A step that changes neither side is one entry, which says `done`. A step whose last entry
says neither `done` nor `failed` is open, and the next sync run of the sync config finishes it first, with entries
that hold that sync run. An entry that leaves its step open repeats what the step said last, `begun` or
`answered`, with why in its `answer`: the sync run that got no answer to a write adds one, and so does a later
sync run that could not finish the step, as one that could not look up a create in doubt, once for each cause:
where the last entry of the step says the same already, nothing is added. So a step can hold `begun` several
times, each with the sync run that wrote it. The steps are `create-github`, `create-local`,
`write-github`, `write-local`, `follow`, `put-in`, `take-out`, `move`, `post`, `receive` and `edit-message`, which
write, and `found`, `renamed`, `drop`, `conflict`, `waits`, `merged`, which marks a text that both sides changed
and that was merged by lines and written, to each side that held another text, `gone`, `skip`, `left`, `back`,
`stays-local`, `take` and `retry`, which do not.
`left` says that a pair is in no sync set of the sync config any more, and `back` that it came into one: after it
had left, or, for a pair that the sync config did not make, the first time the sync config merges it. An entry
`take` names a choice of `coduck gh sync take` that the sync run took out of those that wait: it holds the side as
`{"side": SIDE}`, SIDE being `local`, `github`, `merged` or `file`, in `to` where the choice was written, and in
`from` where it was dropped because it had nothing left to settle. An entry `retry` names a failure that
`coduck gh sync retry` had the sync run try again.

With `-j`: `format`, `config`, and `entries`, a list with for each entry `at`, `run`, `digest`, the digest of the
sync config, `step`, `step_id`, `local`, `github`, `attribute`, `from`, `to`, `login`, the login a write to GitHub
was made under, `result` (`begun`, `answered`, `done` or `failed`) and `answer`. A text in `from` and `to` is the
number of its lines and its digest, and an issue status its name.

It is refused for a name that is not registered, and prints the log of a retired sync config. It asks GitHub
nothing, needs no gh, reads no screen name, and works while a sync run goes.

#### `coduck gh sync retire`

`coduck gh sync retire NAME` ends the sync config NAME and prints `retired sync config NAME`: no sync run is made
for it any more. Its pairs stay in the database, each `twin` field stays in its issue, and its sync log stays;
nothing is closed or deleted on either side, and the name stays taken. It is refused for a name that is not
registered and for a sync config that is retired already. It asks GitHub nothing, needs no gh and reads no screen
name. It writes the database, so it waits for the write of another process, as said above.

It is refused as well while the sync config has an open step, in the words `the sync config NAME has an open step,
step N, STEP of ISSUE, and is not retired while it has one: ...; run coduck gh sync run NAME first`. Only a sync run
of its own sync config finishes an open step, so the open step of a retired sync config would hold its issue back
from every other sync config for good. The open steps are read in the transaction that retires. `coduck gh sync
new -r NAME` retires NAME as well and is refused alike: once before it asks GitHub anything, and once more in the
transaction that registers and retires.

A sync config whose file in `configs/` is gone or no longer has its digest gets no sync run, so nothing can finish
an open step of it. `retire`, and `new` with `-r`, are not refused for such a step: they retire the sync config,
which is the way on from it, and the step stays open in the sync log, where it keeps every sync config from
creating a counterpart for the issue it names.

#### Assignees and milestone

`assignees` and `milestone` are sync attributes: a sync config syncs them unless `sync.fields` leaves them out or
`sync.excluded_fields` names them. `sync.value_mappings` can hold rows for each, and each of the three filters can
name them, `assignees` as `{ all = [...] }` or `{ any = [...] }` and `milestone` as a list of which an issue holds
one.

- **An assignee** is the same text on both sides, a local assignee and a login, unless a row of
  `sync.value_mappings.assignees` names it. In a sync config for CoDuck the reviewer's name, `coduck.webuser` or
  else git's `user.name`, stands for a login: `username` under `github`, or the login gh runs as where the sync
  config names none. A local assignee written as that login, in any case of its letters, is the reviewer too: it
  is sent as the login, the login arrives as the reviewer's name where the local issue names neither, and nothing
  is written where it names either. A row that names the reviewer's name takes it over, and the login then has no
  counterpart; a row that names the login for another name takes the login over, on both sides; and where no
  setting names a reviewer, no name stands for a login. For files nothing stands for a login, and `username` does
  nothing.
- **A milestone** is the same text as the title of a milestone of the repository, unless a row of
  `sync.value_mappings.milestone` names it. It is sent by the number that GitHub gives the milestone of that title,
  in a create and in an update of the issue, and none is sent as null. The sync creates no milestone.
- **What a sync run asks.** For each repository it meets, the one it creates twins in and that of each twin, a sync
  run asks GitHub `GET repos/OWNER/NAME/assignees/LOGIN` once for each login, and reads the milestones of the
  repository once, `GET repos/OWNER/NAME/milestones`. GitHub answers the question about a login exactly in case,
  404 for one written in another case than its account, while its write assigns a login in any case. So where
  the question answers 404, the sync run reads the logins that can be assigned in the repository,
  `GET repos/OWNER/NAME/assignees`, by pages, once and only then. A login that this list holds in another case is
  sent in the spelling of the list and does not stay local, and the local issue keeps its own spelling; where
  GitHub refuses the list, the login stays local. It asks about the assignees and the milestones of the local
  issues it may write, those that have a twin or are in the local sync set, and only about a value that the rows
  give a counterpart. `plan` and `new` ask the same. What GitHub answered is kept for that one sync run, or for
  the one plan: the next sync run asks anew.
- **What stays local.** A local assignee whose login GitHub cannot assign in the repository of the twin, and a local
  milestone whose title that repository lacks, is never sent, in a create, an addition or an update, and stays in
  the local issue; the other assignees of the issue are synced as usual. The sync log names it in one entry
  `stays-local`, with `local`, `github`, `attribute` and, in `from`, the values that stay local, a list for
  `assignees` and the title for `milestone`; `to` is null. The entry is written by the sync run that first finds the
  value, and again only after the value changed; for a milestone that is where the last entry of the sync log about
  the milestone of the local issue does not name it. The report of that sync run names it too, since it is made from
  the sync log: a line `stays local LOCAL TWIN ATTRIBUTE: VALUES`, and with `-j` an entry of `stays_local`. It is no
  open item and changes no exit status, and a plan shows no write of it, also for a pair that the plan finds through
  its `twin` field. Once GitHub can take the value, the next sync run sends it.
- **Only what the sync would send stays local.** An assignee that cannot be assigned has no counterpart on GitHub
  as a local name, and the login an issue on GitHub holds still means that name: a pair whose two sides hold it is
  equal, and a login that GitHub took off the twin is taken off the local issue. A milestone that the repository
  lacks is kept back where the merge of its pair would write it to the twin. One that both sides held is
  merged as ever, so a milestone renamed on GitHub arrives with its new title and one deleted there is taken out
  of the local issue. The sync base of a pair never takes in a milestone that stays local: it holds what the two
  sides last shared, so where GitHub changed the milestone of the twin meanwhile, both sides changed, which is a
  conflict, also once the repository has the local milestone; a choice of the local side for it is kept back in
  the same way, until the repository has the milestone. A pair that has no sync base of its milestone, as one
  found through a `twin` field written by hand, on another machine or after the database of the sync was lost,
  keeps a milestone that the repository lacks back as well, whatever its twin holds: it is no conflict and is
  named as any other that stays local. Once the repository has the milestone, the two sides of such a pair hold
  two values that differ, which is a conflict as for every sync attribute of a pair with no sync base, and
  nothing is sent.
- An answer of GitHub that holds other assignees or another milestone than the sync sent is a step that failed, as
  for every sync attribute.

#### A project sync

A sync config rooted in a project, `[project]`, is a project sync: it pairs the issues in one GitHub Project,
whatever their repository, with the issues on the board of one project in CoDuck, or with the files that a pattern
matches, with a folder `archive`. [The GitHub sync](sync.md) says how to use one. The sync of a project has not
been run against GitHub yet: it is built against GitHub's published schema for a GitHub Project and tested against
a stand-in that follows that schema.

**What `new` checks.** Beside the checks of every sync config: `project.github.create_in` names the repository in
which a new twin is made, which the schema asks for; the project in CoDuck is a project of the current state
repository whose file can be read; where the answers of GitHub name the scopes of the login of gh, `project` is
one of them; gh reads the GitHub Project; and GitHub says that the login may change it. The repository of
`create_in` is checked as the repository of a product sync is, and the issue statuses that the rows name are those
of that repository. A sync config whose GitHub filter names `projects`, of either root, is refused where gh cannot
read one of those GitHub Projects.

**The sync sets.** On the local side a project sync selects the issues whose names the list `issues` of the
project's file holds, and not an issue that is on the board only through an issue it is a part of; for files, the
issue files that the pattern matches and that do not lie in `archive`, at any depth, whatever the pattern says. On
GitHub it selects the issues that are items of the GitHub Project and not archived; pull requests and drafts among
the items are no part of it, and no plan or report names them. Each side then passes the filters as in a product
sync.

**What a look reads.** Every look reads the list of the items of the GitHub Project, 100 at a request, with the
node id, the repository, the number and the update time of each issue, and then reads by its number each issue of
that list whose update time is not the one the database holds for it. It asks for the list with what the filters
of the sync config can select, as the `query` of the list, which GitHub reads in the words of a filter of a
project view, so that the requests of a look follow the sync set and not the size of the GitHub Project:

- **labels**: `label:"NAME"` for each label of a choice of `all`, and one `label:` with every name in quotes and
  commas between them for a choice of `any`;
- **the state**: `is:open` where every state that the GitHub filter names is one of an open issue, and `is:closed`
  where every one is one of a closed issue, by the issue statuses of the repository of `create_in`;
- **assignees**: one `assignee:` with every login and commas between them for a choice of `any`, however many
  logins, and `assignee:LOGIN` for each login of a choice of `all`;
- **milestones**: one `milestone:` with every title in quotes and commas between them.

The list is asked for once, with all of these in one query. The GitHub filter goes in its own names. A label, an
assignee and a milestone of `[sync.filters]` go as the one name on GitHub that the attribute value mapping counts as
the same, the reviewer's name as the login it stands for: a choice of `any` and a milestone are not sent where a
name has no such name or several, and of a choice of `all` of assignees such a name is left out. Where both filters
name labels or assignees, both are sent, and where both name milestones, the titles that both name. The list never
lacks an item that the filters pass, and the plan applies the filters itself, as before: what is sent may select
more than they do, never less. Not sent are an author, the states of `[sync.filters]`, a label and a milestone
whose name holds a double quote or a comma, and a login of other characters than letters, digits, a hyphen and an
underscore. GitHub answers a qualifier that it does not know with no item and with no error, so only the four
qualifiers that were tried on GitHub are sent, on a GitHub Project of 7,575 items
on 2026-12-18; and a local state of `[sync.filters]` stands for issue statuses of each repository, while the items
are of any. No time is sent: every look lists every item that passes. Where nothing can be sent the look reads
the whole list, by the request that names no query. A sync config whose GitHub filter names `projects` reads the
whole list of the items of each of those GitHub Projects at every look too, for which issues are items alone.

A list that was asked with a query lacks an issue that passes it no more, as a twin that lost a label, and such an
issue can be an item still. So the look asks GitHub about each issue that it knows as one of the GitHub Project
and that its lists lack, by its node id, 100 in a request, for its update time and for its item in each GitHub
Project: the twins that the local issues of the sync set name, the twins of the pairs for which the pairs cache
keeps whether they are in the project, the twins of the local issues with a failure of a step of the project, and
the issues that the database holds as items with values that pass the filters, so that what a look asks about
follows the sync set, whatever the database holds. One whose update time is the one the database holds is taken from
there. One whose update time is another, that is in another repository now, or that GitHub cannot resolve is read
by its number, as a twin is, with what that read does for a twin that moved, was deleted or cannot be read.
Whether such an issue is an item is taken from that answer, an archived item being none, and never from the list:
no look takes an issue for no item because a list that was asked with a query lacks it. A twin of the sync set
that the database does not hold is read by its number first, as before, and asked about by the node id of that
read. A look that reads the whole list asks about no issue: what that list lacks is no item. The request by node
ids asks for the field `projectItems` of GitHub's published schema and was not run against GitHub.

A twin whose `twin` field names an address that is no item, while the node id that the database keeps for
that address is the node id of an item, was transferred: the look takes that item as the twin at its new place,
with no request, so that the sync run follows it, as it follows a twin that a read by its number found moved, and
creates no local issue for it. That holds for a twin of any local issue of the store, also one in no sync set,
whose twin no read by number asks for. It rests on an issue keeping its node id and its item when it is
transferred, which has not been run against GitHub.

**Creates.** A new twin is created in the repository of `create_in`, and is then put into the GitHub Project by a
request of its own, before its pair is committed; the first entry of the create in the sync log names the
repository and, in `to` under `projects`, the GitHub Project. Where that request gets no answer, the create stays
open and the next sync run finishes it; where GitHub refuses it, the pair is committed and the refusal is a failed
step `put-in` of its own, which stays until a side changes. That request is sent only where the GitHub Project
holds no item of the twin: a sync run that finishes a create which an earlier one began leaves an item that is
there as it is, also one that was archived since, and commits the pair as in on both sides, so that its plan reads
the twin as taken out and takes the local issue out too. A new local issue in CoDuck gets the product of the
project and goes onto the end of its board, in the commit that makes it; a new file is made at the path of
`create_in`.

**The sync attribute `projects`.** Its value is whether an issue is in the project. It is merged as every sync
attribute is, each side against what it held when the two were last equal:

- a local issue that left the project has its twin taken out, the step `take-out`: the item of the twin is
  archived, never deleted;
- a local issue that came back has its twin put in, the step `put-in`: an archived item is restored, and where the
  GitHub Project holds no item of the twin, one is added;
- a twin that left the GitHub Project has its issue taken off the board, by the change that `coduck project remove
  PROJECT issues ISSUE` makes, written by `gh-sync`, or its file moved into `archive`, under its own name, the step
  `move`; a file whose name another file of the archive has is not moved, and that step is a failure that stays
  until the file has another name;
- a twin that came back has its issue put onto the end of the board, by the change that `coduck project add
  PROJECT issues ISSUE` makes, or its file moved back to the path it had, which the pairs cache keeps, and where it
  holds none, to the path that `create_in` gives for the twin;
- a pair that the sync config merges for the first time, with one issue in and the other out, is put in on the
  side that is out.

Before a write to the GitHub Project the sync run reads the items of the twin, and after it again: a step after
which GitHub holds another than was sent has failed. A file is moved only to a path that is free, and only while it
is as the sync run read it. No other project of either issue changes, and neither issue is closed or deleted. A plan
shows such a step as `put into`, `take out of` or `move to`, with the project or the path, and a report holds it in
`pushed`, for the GitHub Project, or in `pulled`, for the board or the file, with the attribute `projects` and
`from` and `to` as `true` and `false`. A plan takes the steps of the project after the writes of every pair. Once
both issues are out, the pair is in no sync set of the sync config, and a sync run leaves it alone. What both sides
held of `projects` when they were last equal is kept for each two projects that a project sync pairs, so two
project syncs of one state repository, which share the pairs of its issues, do not read each other's projects. A
failure of such a step is kept under those two projects as well, with whether each of the two issues was in the
project, so each project sync keeps its own failure of one issue, and tries the step again once either issue is in
or out otherwise. After a yes at the terminal, an issue that was put onto the board or taken off it since the plan
was made has changed, and is skipped as any issue that changed is.

A project sync that leaves `projects` out of what it syncs has the same sync sets and the same creates, and takes
no step `put-in`, `take-out` or `move`. A product sync never syncs `projects`.

**A sync run that was cut off.** An open step `put-in`, `take-out` or `move` is finished by the next sync run of
the sync config, before its plan: it reads the items of the twin, the board, or whether the file is still at the
path it had, takes the step where that is not yet as the first entry of the step says, and commits the pair with
what both sides then hold. A step whose local issue is gone, or whose `twin` field names another issue than the
step by then, is not taken and has failed, and so has one whose twin cannot be read any more; a step whose request
gets no answer stays open. Each entry that finishes such a step holds that sync run, the one that says a request
got no answer among them, so its report lists a step it finished under `pushed` or `pulled` and a step it left
open under `failures`, with which it ends with 1; one that it ended as `failed` is no failure of it, as a write
that never happened is none.
A move that stopped once the file stood at both paths is finished: the file at the new path is then a second name
of the file or, where the system links none, a copy of its bytes, which gets the mode and the times of the file.

#### Comments in a sync run

A sync config for issues in CoDuck syncs the sync attribute `comments` unless its `fields` leave it out or its
`excluded_fields` name it; one for files that names it in `fields` is refused, since a file has no threads. What is
synced is the mirrored thread of an issue (see [How comments are kept](#how-comments-are-kept)) with the comments
of its twin: every other thread stays local. No command of the sync starts a mirrored thread: the reviewer does, on
the page, and a comment that arrives starts it where the issue has none.

For each pair that a sync run merges, after every other step, in this order:

- `post`: each message of the mirrored thread that holds no address of a comment is posted to the twin, in the
  order of the thread, one request at a time, with its text as it is and nothing in front of it, under the login of
  gh. The message then gets the address of its comment by an `edit` event, written as `gh-sync` on the agent's side.
  GitHub says that a comment holds no more than 65536 characters, so a longer message is refused where it is
  written into the mirrored thread.
- `receive`: each comment of the twin whose address no message of the thread holds is written as a message, under
  the GitHub login of its author, at the time of the comment, on the agent's side, with the address of the comment.
  The sync writes that time in the form every other message has, as `2026-12-18T06:19:48+00:00`, whatever form
  GitHub gave it in, and so the opening and the mark of a thread that the comment starts.
  `coduck watch` prints a line for it under that login.
- `edit-message`: each message whose comment was made or edited since the comments of the twin were last read, at
  the update time the twin had then or later, and holds another text than the message has, gets that text by an
  `edit` event: after an edit on GitHub, and where GitHub keeps a text otherwise than it was sent. Where the
  comments of the twin were never read, every such message does. A comment that was deleted on GitHub keeps its
  message, and a message is not edited locally.

The address that a message holds decides everything: a message that holds one counts as posted, also where its
comment is on another issue than the twin, as after the `twin` field was changed, and no comment that a message
holds the address of is brought in. A message and a comment are paired by the number of the comment, the digits
after `#issuecomment-` at the end of that address: GitHub keeps the number when it transfers the issue and changes
the rest of the address, so the comments of a twin that the sync followed to another repository are not brought in
again. The database of the sync decides no pairing, so nothing is posted or brought in twice after it was lost. The
comments of a twin are read at the first look, and after that where a look found that the twin changed since they
were last read. On GitHub an edit and a deletion of a comment both moved the update time of its issue, to the time
of the edit or the deletion, and the list of changed issues showed the issue 6 to 11 seconds later, while the list
of an issue's comments showed a new comment at once: each was measured once and is no promise of GitHub. Where
they cannot be read, the sync run takes no step on the thread of that issue and leaves an
open item of the kind `failure` for its `comments`, and the next sync run reads them again.

A step of the comments is in the sync log as every step is, and holds no text of a message: a `post` holds the id
of the message in `from` and, once GitHub answered, the address of the comment in `to`; a `receive` the address in
`from` and, once it is done, the id of the message in `to`; an `edit-message` the id in `from` and the address in
`to`. The report names what was posted and what was brought in, as `posted` and `received`, and each edit of a
comment that was taken into its message, as `edited`, with `comment` and `message` as those two, and in its text:

```
  posted             LOCAL  GITHUB  message ID as ADDRESS
  received           LOCAL  GITHUB  ADDRESS as message ID
  edit taken         LOCAL  GITHUB  ADDRESS into message ID
```

So a sync run that took an edit does not print `nothing to write`.

GitHub has no way to make a post safe to repeat. The first entry of a post is committed before the request, and a
post that got no answer is not sent again by that sync run: its step stays open. While a post of a thread is open,
the plan of every sync config holds no step of that thread, and a sync run does not read the comments of its twin:
nothing more of the thread is posted, and nothing is brought in, in a later round and in a later sync run alike,
since the post may have made a comment that no message holds the address of yet. The next sync run of the sync
config that began the post finishes it before its plan: where the step holds the address that GitHub gave, it
writes that address into the message; else it waits until the first entry of the step is 15 seconds old, reads the
comments that its login wrote on the twin since the step began, and takes the first that has the text of the
message and is the comment of no message, or, where there is none, leaves the message to be posted; where it cannot
read them, the post stays open, and the sync run names it in `failures` and ends with 1 once it carried out its
plan. Each entry that finishes such a step holds that sync run, and a post that it
finished is in `posted` of its report. A `receive` that was left open is done where a message holds the address of
its comment, and the report names it; an `edit-message` that was left open is done where the message has the text
of its comment, once the comments of the twin are read; and each is `failed` otherwise, and made again by the plan.

The answer of a post is compared with the text of the message. Where GitHub answers with another text, the step is
`done` all the same, since the comment is there and a step that failed would have the message posted again: its
last entry says, as its `answer`, that GitHub keeps another text of the comment than was sent, and the message
takes the text of its comment by an `edit-message` once the comments of the twin are read.

A post that GitHub refuses has failed for good. It is an open item of the kind `failure` for the `comments` of the
issue, with which the sync run ends with 3; the messages behind it in the thread wait, so that the comments keep
the order of the thread, while comments still arrive; and it is posted again once that failure is tried again. The
failure stays while its message is the first of the thread that holds no address, also through a sync run in which
the pair of the issue is in no sync set.

## Runnable blocks and their outputs

A fenced block of Python or SQL can be marked as runnable, and what it printed is kept right after it in an output
block. Both are plain Markdown, which reads as code wherever Markdown is shown, and both can be written by hand: for
code you ran in a shell, the output block is the record of what it printed and what it ran on. CoDuck never marks
an output as current or stale; an author may change the code and its outputs freely.

### A runnable block

A fenced block whose first line goes on, after its backticks, with `python run` or `sql run` is a runnable block; the
first word is read in any case, so `Python run` runs too. A block marked `python` or `sql` alone is only coloured, so
that code that shows something never runs.

A third word is the name of a file the block is a part of: `python run invoice.py`, `sql run prices.sql`. A name holds
letters a to z in either case, digits, dots, hyphens and underscores, at most 64 characters, and names no folder:
`.` and `..` are no names.
Within one text (a comment, the description, a note, a Markdown file) the blocks of one kind that carry one
name are the parts of one script, in the order they stand: a later part sees what an earlier one made. A block
without a name is a script of its own, and SQL and Python never share anything.

Anything else after `run`, as a second name or a name with a slash, and `run` after another word than `python` or
`sql`, as `mermaid run`, makes the block a plain block, coloured or drawn as it would be without `run`, and the page
says why above it.

### An output block

Right after a runnable block, with blank lines only between, comes one output block per configuration the code ran
on. A SQL block that ran on DuckDB 2.0.1:

````markdown
```sql run
SELECT p::DOUBLE AS price, round(price, 2) AS cents FROM (VALUES (2.675), (0.125), (1.005), (0.015)) t(p);
```

```output v1
duckdb: 2.0.1 (8d78114e90)

┌────────┬────────┐
│ price  │ cents  │
│ double │ double │
├────────┼────────┤
│  2.675 │   2.67 │
│  0.125 │   0.13 │
│  1.005 │    1.0 │
│  0.015 │   0.01 │
└────────┴────────┘
```
````

The block opens with `output v1`, `v1` being the version of this form. Then come the header lines, one empty line,
and the text exactly as it was printed, line by line: a carriage return ends a line as a line feed does, and a NUL
character reads as the replacement character, as Markdown reads them. A header line is a name, a colon and a value:

- `duckdb`: the version and, in brackets, the source id, as `PRAGMA version` gives them: `duckdb: 2.0.1 (8d78114e90)`.
- `python`: the interpreter's version, for a Python block: `python: 3.14.0`.
- `packages`: the name and version of each package the code loaded, apart from duckdb and Python's own, separated by
  commas: `packages: pandas 2.2.3, numpy 2.1.0`.
- `extensions`: the DuckDB extensions loaded beyond those built in, separated by commas: `extensions: tpch`.
- `exit`: the program's exit status, when it is not 0: `exit: 1`.
- `stopped`: why the run was stopped, or why later parts did not run: `stopped: time limit 60 s`.

Leave out a line that has nothing to say; a line with an empty value says nothing, as if it were not there, and a
value holds no line break. The header may be empty: the block then starts with the empty line. A
Python block's output looks like this:

````markdown
```output v1
python: 3.14.0
duckdb: 2.0.1 (8d78114e90)
packages: pandas 2.2.3, numpy 2.1.0

(2.675, 2.67)
```
````

`duckdb -version` prints what the `duckdb` line needs, as `v2.0.1 (Cyanoptera) 8d78114e90`, and that line will do as
it is: the page reads the first version number in the value, and ten hexadecimal digits anywhere in it as the source
id. In Python, `sys.version` and `duckdb.sql("PRAGMA version").fetchall()` give the same.

How the page reads an output block, so that one written by hand works:

- The names are read in any case and in any order, and so is the word `output`; `v1` may be left out: `output`
  alone is read as `v1`.
- A line is a header line only when it starts with one of the six names and a colon. A block whose first line is
  neither a header line nor empty has no header and is all text, and the page says that it does not say what it ran
  on. So an output whose first line is `total: 2.81` is not taken for a header.
- Without the empty line, the header ends at the first line that is no header line, and the page says it read the
  header leniently.
- A name given twice is shown twice.
- An output block of another version, as `output v2`, is not read: the page shows it as a plain block and says so,
  and does the same for an output block that follows no runnable block.
- A text that itself holds a line of three backticks needs a longer fence around the output block: four backticks,
  or one more than the longest run of backticks in the text.

### What the page shows

Wherever the page renders Markdown (the description, comments, notes, previews, a Markdown file's rendered and split
views, a file opened read only), a runnable block has a head: its kind; its file name, with "part 2 of 3" and arrows
to the part before and after when the script has several parts; what each of its outputs ran on, as the DuckDB
version, as the Python version (`python 3.14.0`) for an output that names Python and no DuckDB, or as "not said";
and Run, with the control beside it that chooses what it runs on: see
[Running a block in the page](#running-a-block-in-the-page).

Its outputs follow it. One output shows its header as chips (the DuckDB version and source id, the Python version,
the packages, an exit status, why it stopped) and then its text. Several are compared with the first: a line says
whether they are the same or how many different outputs there are, and they show side by side, one under another,
or as a diff of their lines. Side by side and one under another mark what differs from the first output, except in
an output that ended otherwise than the first, by an exit status or a stop, where marking every line would only be
noise. The view you choose, Table or Text, and an output shown in full stay while the page is open, for the few
hundred blocks you chose on last, and blocks of the same text share them.

Where an output is a table that DuckDB's command line program drew, the page reads it back into cells and shows a table:
the column names, their types, the rows, NULL set apart, numbers to the right, the line of dots where DuckDB left rows
out, the column of dots where it left columns out, and the lines it printed under the table, as `1000 rows (40 shown)`.
Lines of dots are rows left out only when those lines say that fewer rows are shown than there are; otherwise, as for a
value that is a dot, they are rows. Compared outputs mark the cells that differ: rows are paired by their text first, so
that a row that came or went is marked whole and the rows after it are not. The diff compares a table row by row, cell
by cell, so that a column that grew wider changes no line. Text shows the output as it is stored, and the copy button
beside it copies it as stored. Text around a table, such as an error, stays text. A table of another program stays text
too, and so does a table one of whose values holds the line DuckDB draws between cells. A value that DuckDB wrapped over
several lines shows as several rows, one per line.

An output of more than 30 lines is folded, and so is a diff of more than 30 lines, with Show all to open it; a folded
output still scrolls sideways. The page builds only what a fold shows, so the browser's find does not see the folded
part of an output until Show all opens it. Choosing a view, Table or Text, or a fold draws that block's outputs again
and nothing else. A comment on a block's lines, or on an output's, sits after the block and its outputs; the plus
beside the code comments on the code, and the one beside an output on that output, or in the Diff view beside the
diff on the outputs together. In the Split view the badge of a thread stands beside the code or the output it is on.

## Products, projects and issues

Besides reviews, CoDuck keeps products, projects and issues: the software there is, the units of work on it, and the
things to do or decide about it. Each is a Markdown file with a header of fields, in a git repository of CoDuck's
own, the state repository, which any program can read and write by the format below. The commands `coduck product`,
`coduck project` and `coduck issue` keep them, `coduck state problems` lists what does not fit, and the server
answers for them in [the HTTP API](#the-http-api). The page shows them and changes them, one change at a time:
see [Issues](#issues), [the inbox](#the-inbox), [Projects](#projects), [Products](#products) and
[Problems](#problems). Issues and projects take comments, kept in refs of the state repository beside `main`: see
[How comments are kept](#how-comments-are-kept) and [Comments on issues and
projects](#comments-on-issues-and-projects).

- A **product** is a piece of software that projects and issues are about, such as CoDuck. It has a title and a
  text, and it may have an origin, the URL of the repository that holds its code, and labels it offers.
- A **project** is a unit of work, about one product, with a brief and a state, open or closed. It names its issues
  in the order of its board.
- An **issue** is something to do or decide about a product: a defect, a feature, a question. It has a state,
  labels, children (the issues that are a part of it), the issues it is blocked by, and pull requests.

### The state repository

- It is the bare git repository `state.git` in the [state folder](#where-the-state-folder-is), by default
  `~/.local/state/coduck/state.git`. Its branch `main` holds every product, project and issue, one
  file each, and the files attached to them and to reviews under `assets/` (see [Attached files](#attached-files));
  each review is a ref beside it, `refs/coduck/branches/PRODUCT/BRANCH/@N`, or `refs/coduck/reviews/NAME` for a
  review opened before 1.5.0 (see [How a review is
  stored](#how-a-review-is-stored)), and the comments on an issue or a project are a ref of their own too (see [How
  comments are kept](#how-comments-are-kept)). CoDuck writes no other ref there.
- The first change that writes something makes it, readable by its user alone, with a first commit,
  `make the state repository`, written as `coduck` on neither side, that holds its `README.md` and the file
  `format`. Before that every read finds nothing and makes nothing. Its format stays 1 though it holds reviews: a
  review ref is a ref beside `main`, as a comments ref is.
- CoDuck reads products, projects and issues only from the commit `main` points at, never from a worktree. Every
  change of one is one new commit on `main`, made under the one write lock as an entry of the log of actions that
  holds the change as data, so that no change is lost when the server and several commands write at once. A change
  is made over what it read: a value set, as a command sets it, over the value it replaced, a text over the text it
  was opened with or replaced, which a later change by another writer is merged with by lines; a new thing lands
  while its name is free. A comment, and every write to a review, is a commit on its own ref instead, made in the
  same way.
- To browse it, clone it, and pull in the clone for what came later:

  ```sh
  git clone ~/.local/state/coduck/state.git ~/coduck-state
  ```

  A clone takes `main` alone, not the reviews or the comments refs. To change a file by hand, change it in the
  clone, commit and push. The state repository refuses a push that does not fast forward and one that deletes
  `main`: pull and push again. Change a field and leave the others as they
  are, and never rename, move or delete a file.
- A commit that CoDuck makes changes only the files its action names, and in each file only the field, the title
  or the text it names: every other byte stays, a field it does not know among them. CoDuck never deletes, renames
  or moves a file there. Its message is one line that names the action, whose first word is one of `make`,
  `create`, `set`, `add`, `remove`, `move` and `attach`, as `create issue 1-wait-never-returns in project 2-p` or
  `set state of issue 1-wait-never-returns to todo`. A change of many things that the page makes as one commit (see
  `POST /api/changes` in [the HTTP API](#the-http-api)) joins the lines of the first ten of its changes that wrote,
  each with a semicolon and a space before the next, and then `; and N more`, as `set state of issue
  448-keep-the-anchor to todo; set state of issue 449-a-test to todo`. Then come the trailers `Role`, `agent` for a
  command and `reviewer`
  for the server, and `Coduck`, the version. Its author and committer are the name of whoever acted, with an empty
  email: for a command the name `-n` gives or else `coduck.cliuser`, for the server `coduck.webuser` or else
  `user.name`, each read in the state repository (see [Names](#names)).
- Its remote, when it has one, is a copy of it elsewhere that the server keeps up to date: see [The remote of the
  state repository](#the-remote-of-the-state-repository). The backup script bundles its `main` and every ref under
  `refs/coduck/` besides (see [Backup and restore](#backup-and-restore)).
- A state repository that CoDuck cannot read as a whole is refused by every command and by the server, which say
  why: something at its path that is no git repository, a repository with a worktree, one without `main`, one
  without the file `format` or whose `format` holds no number, and one in another format than 1, as a newer CoDuck
  writes it. Move what is in the way, and the next change makes a new state repository.

### The remote of the state repository

A remote is a git repository elsewhere, private unless you decide otherwise, that the server pushes the state
repository to: the backup, so that a lost disk does not lose your reviews, products, projects, issues and their
comments.
Until there is one, the page says so in a notice under the bar (see [The top bar](#the-top-bar)).

- **It is an ordinary git remote.** The setting is git's own key `remote.origin.url` in the state repository's own
  configuration. `coduck state remote set URL` and the page's dialog set it, `coduck state remote remove` and Take the
  remote away take it away, and they write that key and nothing else; `git -C ~/.local/state/coduck/state.git remote -v`
  shows it too. CoDuck reads no other setting of the remote, and git pushes there as your git configuration says.
- **Making the push work is yours.** CoDuck owns no credentials: it keeps no password and asks for none. Let git in by
  git's own means, as an ssh key that ssh can use without asking, or git's credential helper for an https address, and
  test it with a push by hand if you like. The test of `coduck state remote set URL` runs in the environment of your
  shell, as with its ssh agent, and the server pushes in its own, which may have none: setting the remote in the page
  tests it where the server pushes. The page and the command show the URL as git has it.
- **What a URL must be.** One line without white space or control characters, and not the origin of a product,
  compared by the host and the path, without regard to case and without a scheme, a user name, a closing `.git` or
  a closing slash, or for a path of this machine, by the repository it names: nothing of CoDuck's state goes to a
  product's repository. Whatever else git takes, CoDuck takes.
- **Setting it runs a test.** Before the key is written, CoDuck pushes what there is to push to the URL, as the
  server would, within 15 seconds; while there is no state repository yet, it asks the remote for its refs with
  `git ls-remote` instead. Only when the test went through is the key written. When it fails, nothing changes, a
  remote set before stays set, and the refusal says git's own words: `coduck: the remote was not set: WORDS`, or
  the same words in the dialog. Setting the URL that is set already runs the test again.
- **What is pushed.** `main`, every review ref and every comments ref, each named by its commit and its full name,
  with `git push origin`, never forced, deleting nothing and sending no tag; no other ref of the state repository is
  pushed, and nothing else of the remote is touched, such as the refs an archive of an earlier version left there.
  The test of a new setting sends the same, so a first push of many reviews or attached files over a slow link may
  not fit in its 15 seconds; `deploy/install.md` says how to push once by hand first.
- **When.** Only the server pushes, besides the test of a setting and the one commit with which `coduck state join`
  takes its letter: once when it starts, at once after a write of its own, within a quarter of a second of a change a
  command made, which moves the signal of a change, and within five seconds of a ref moved by hand, all that changed in
  one push; the server makes one push at a time, and the test of a new setting runs beside it, as two settings at once
  run two tests, which do each other no harm, since none of them forces. With no server running nothing is pushed, and
  the next server pushes what came meanwhile.
- **A failed push** loses nothing: every write waits in the log of actions until the remote takes it. The server
  keeps the outcome of the last push in memory, with git's words as git gave them, but the user and password of a
  URL in them, and the page shows them in its notice and counts one on the cog; as soon as a push goes through, the
  notice and the count go. A push that has not ended after five minutes is stopped, with every process it started,
  and counts as failed. A ref a push could not bring because the remote could not be reached goes again after the
  next fetch that reaches it; a ref the remote's own rule refused, as a hook's, goes again with the next change of
  any ref here, a write of this machine or one taken in from another instance, which takes along what the failed
  push did not bring, and never for its own sake; and Try again, in the notice or the remote's dialog, fetches and
  pushes at once. A ref the remote refuses because it moved, as after a push there from another
  instance, is fetched at once, what this instance wrote is made again on what came in, and the ref is pushed again,
  at most 50 rounds in one turn, the next turn going on after its pause where the remote kept moving. While pushes
  fail, what was written since the last push that went through is on this machine alone.
- **The fetch.** The server fetches `main`, the review refs of both families, the comments refs and the pins ref
  from the remote into `refs/incoming/`, a place of its own, by refspecs on its command line: no setting is written,
  no tag and no `FETCH_HEAD`, nothing under `refs/coduck/`, and nothing is pruned, so nothing the remote lacks is
  ever deleted here. It fetches every 10 seconds while a page was open within the last minute, every 2 minutes
  otherwise, at once on Try again and when it starts, and at once after a push refused because the remote moved.
  It then takes in what other instances wrote: a ref the remote holds ahead of this one is set to it, and where this
  instance wrote to a ref meanwhile, its writes are made again on what came in, in the order they were made, each
  by its landing rule, or held back with the reason, as `coduck held list` lists them. A ref a hand rewrote at the
  remote, one that holds a commit no write of CoDuck made while the remote moved on, and one a hand took away here
  while the remote holds it, are said, in the remote's view and by `coduck state problems`, and never taken in. Besides
  the server, two commands fetch: `coduck state join`, from the remote it joins, and `coduck state migrate`, into
  `refs/incoming/` too, before [the step to format 9](#the-step-to-format-9), where it takes in what the remote holds
  further than this instance, pushes nothing, and compares the rest; no other command does.

To restore the state repository from its remote, see `deploy/install.md`.

### The format, version 1

The top of `main` holds `README.md`, which says what the repository is, `format`, one line with the number of the
format, `1`, and the folders `products/`, `projects/` and `issues/`, one per kind, which hold files alone. Anything
else at the top, as `.github/` or notes of your own, is left alone.

**Names.** A file is named by an id and `.md`, or by an id, a hyphen, words and `.md`: `12.md` or
`12-notes-on-a-finished-review.md`. The name without `.md` is what a reference holds and what the command shows.
It never changes, and a file never moves.

- An id is a number without leading zeros, as `12`, with lowercase letters before it for something brought in from
  elsewhere, as `r5`. `R5` and `007` are no ids. A new file gets one more than the highest id of digits alone
  among the names of its kind, or 1: the ids of products, of projects and of issues each count by themselves. An id
  need not be unique, since the name is what identifies a file: `7.md` and `7-other-words.md` are two issues.
- The words are made from the title a thing has when it is made, and never change after: the title in lowercase,
  `ß` as `ss`, accented letters made plain, apostrophes left out, every run of characters other than `a` to `z` and
  digits made one hyphen, no hyphen at either end, and cut after the last whole word that keeps them within 60
  characters. A letter that has no plain form, as `ø`, is no letter of a word and ends it: `smørrebrød` gives
  `sm-rrebr-d`. A title that leaves no words, or whose first word
  is longer than 60 characters, gives a name of the id alone. `A diff of 1e5 lines (or more) hangs the page` gives
  `a-diff-of-1e5-lines-or-more-hangs-the-page`, and `CoDuck's page` gives `coducks-page`.

**The header.** The form of a header is a specification of its own, the
[Issue File Header Specification](headers.md): it says exactly where a header is, what each of its lines reads as
and what is an error, and the package ships the cases that both of CoDuck's readers are tested on, with the schema
of the fields of an issue file, under `coduck/stored/issuefile/1/`. In short, a file opens with a line of exactly
three hyphens, the fields, and a second line of three hyphens, and a file that opens with anything else has no
header:

- a field is `key: value`, or `key:` followed by one line per item of two spaces, a hyphen, a space and the item,
  or `key: [item, item]`;
- a key is a letter followed by letters, digits and hyphens;
- every value and every item is text, on one line;
- lines end in a line feed alone;
- no comment, no empty line and no value inside a value.

The order of the fields carries no meaning. A field the format does not name is kept and shown as written, and a
field that appears twice is a problem of the file. A list with no items and a field that is not there mean the
same, and CoDuck leaves out a field whose list has become empty. Blanks around a value and around an item of a
bracket list are dropped, and so are blanks at the end of an item line. A value or an item that has the same quote
character at both ends, single or double, loses that pair; any other quote stays, and nothing inside quotes is
read specially. In the bracket form the text between the brackets is split at every comma, also a comma between
quotes, so an item that holds a comma needs the form with one item per line. CoDuck writes a list one item per line,
so that a change to a list shows as one line in a diff, and quotes a value only where reading it back would lose
something: blanks at its ends, the same quote at both ends, or a `[` that opens a value of a field that takes one.

**The header is not YAML.** A header CoDuck writes reads as YAML too, which is why a git host shows it as a table,
but a program must read and write it by the rules above, not with a YAML library as it comes:

- every value is text: `13` is no number, and `2.10` is not 2.1;
- a `#` in a value is text: in `title: fix for #12` the value is `fix for #12`;
- a value can start with any character but `[`;
- quotes have no escapes, and a comma between quotes still splits a bracket list;
- a key with nothing after it is an empty list;
- an item line is exactly two spaces, a hyphen and a space: a YAML library that writes items at the start of the
  line, or wraps a long value onto a second line, writes a header CoDuck cannot read;
- a comment, an empty line and a nested value are problems of the file.

**The title and the text.** The title is the first line of the body, below the header, that is a heading of level
one: up to three spaces, a `#`, and then a blank or nothing, outside a fenced block of three or more backticks or
tildes. It is taken without the blanks around it and without a closing run of `#` that stands after a blank or
alone, so `# Fix # #` is the title `Fix #`, and `# C#` is `C#`. A heading underlined with `=` is not read. Without
such a heading, or with an empty one, the title is the name of the file. Everything after the title line is the
text; a file without a title line is text throughout.

**An issue** needs a header with `product` and `state`, and may hold these fields:

- `product`: the product it is about, one value;
- `state`: one of the seven states, one value;
- `labels`: free text, for filtering;
- `children`: the issues that are a part of it, in the order a board shows them;
- `blocked-by`: the issues that block it;
- `pull-requests`: pull requests as `owner/repo#N`;
- `reviews`: the reviews of its work, by name, in order;
- `assignees`: the people it is assigned to, each as free text;
- `milestone`: its milestone, free text, one value;
- `twin`: the issue on GitHub it is paired with, as `owner/repo#N` with N of 1 or more and no leading zero, one
  value.

`assignees`, `milestone` and `twin` came with 1.8.0 and made no new format: an older version keeps them as written
and shows them with the fields it does not name, and a file that held a field of one of these names before is read
by the rules above from 1.8.0 on. They are what the GitHub sync keeps equal to an issue on GitHub, and it writes the
`twin` itself. `coduck issue set` and `unset` write the twin and `coduck issue add` and `remove` the assignees; the
milestone has no command, and is written by hand or by the GitHub sync. By hand it is the line `milestone: VALUE`
in the header of the file of the issue, changed in a clone of the state repository as
[The state repository](#the-state-repository) says, or in the header of a file of a folder that the GitHub sync
syncs; [Twin, assignees and milestone](issue.md#twin-assignees-and-milestone) says it step by step.

The seven states are the same for every product. Five are open: `inbox`, reported and not triaged yet; `proposed`,
written as a part of planned work and not accepted yet; `todo`, accepted, with work not started; `in progress`; and
`paused`, started and stopped for now. Two are closed: `complete`, done, and `cancelled`, not done and not to be
done.

The inbox is the issues in the state `inbox`, and nothing else decides it. Something that is reported, as a defect
an agent finds, is made in the inbox, and triage gives it `todo` or `cancelled`. An issue written while work is
scoped, in a project or as a part of another issue, is made `proposed`, and is accepted by giving it `todo`. An
issue is blocked while an issue its `blocked-by` names is open; a name that leads nowhere, and an issue that cannot
be read, block nothing. What an issue is a part of is not in its file: CoDuck reads it from the projects and the
issues that name it.

**A project** needs a header with `product` and `state`, and may hold these fields:

- `product`: the product it is about, one value;
- `state`: `open` or `closed`, set by hand and never read from its issues;
- `labels`;
- `issues`: the issues of its board, in the board's order;
- `reviews`.

Its text is the brief. Its board shows its issues in their order, each with its children below it in theirs.

**A product** needs no header at all: an empty file is a product whose title is the name of its file. It may hold
`origin`, the URL of the repository that holds its code, one value, and `labels`, the labels it offers for its
issues and projects, which may carry others too. A product whose last field goes loses its header, unless the text
below it opens with a line of three hyphens: then the header stays, empty, so that the text is not read as one. An
empty header is a header with no field.

**References.** `product` names a product, `children`, `blocked-by` and `issues` name issues, each by the name of
its file without `.md`, and `reviews` names reviews by their names, exactly: `19` names `issues/19.md` and never
`issues/19-wait-never-returns.md`. Nothing names a project. In the text below the header, a file names another with
an ordinary Markdown link to its real path, and no relation is read from it. A name in `reviews` is here when the
state repository holds a review of that name, and shows as not here otherwise, as a review of another copy may; a
command or the page writes into `reviews` only the name of a review that is here, and takes one out as written,
here or not. `reviews` keeps its order, as `issues` and `children` do.

**When and by whom.** When a thing was made, and by whom, is the author date and the author of the newest commit
that added its file, merges left out; when it was last changed, and by whom, is the newest commit that touched it.

**Between files.** Nothing makes one file agree with another: anyone can write a file, and git merges what two
copies did. CoDuck checks when it reads, shows what does not fit with the thing it belongs to, and repairs nothing:
it removes no name that leads nowhere and rewrites no file it did not set out to change. A loop of `children` or of
`blocked-by`, and an issue that is its own child, are shown as written: a board shows each issue once and marks
where a loop closes, and issues that block each other in a loop are all blocked. A closed project may name open
issues, and a complete issue may have open children: no state is read from another file.

### What does not fit

`coduck state problems` lists every file that breaks the format, every name that leads nowhere and every review ref this
version cannot read, as `path:line: problem`, without the line where there is none, sorted by path, then by line,
those with no line first. The server's `/api/problems` and the thing a problem belongs to show the same. A file or a
review CoDuck cannot read stops nothing else.

A thing whose file breaks one of these uses no field. The command shows it with its problems and its file as it is,
and refuses every change of it, and a new issue in it, with its first problem. A project that cannot be read shows
no board, and its issues are still issues; a product that cannot be read shows by the name of its file and keeps
the issues and projects that name it.

- a header CoDuck cannot read: `an empty line inside the header`, `a comment, which the header does not take`,
  `an indented line that is no list item`, `not a field in the form key: value`, `the field state appears twice`,
  `a list that opens with [ and never closes`, a header that is never closed, and Windows line endings;
- a file of an issue or a project without a header;
- no product or no state: `the header has no product`, `the header has no state`;
- a list where one value goes, two values or a value in brackets: `state takes one value`, and so for the `twin`
  and the `milestone` of an issue. A list on lines of one item is no such list: it gives that item as the value. An
  empty value, a pair of quotes with nothing between among them, is none, as a field left out is;
- an unknown state: `"active" is no state; a project's state is open or closed`;
- a twin in another form: `"owner/repo#0" is no twin in the form owner/repo#N, with N of 1 or more`, so that
  nothing takes an issue for paired by a twin it cannot read; and a milestone of blanks alone:
  `the milestone holds no more than space`;
- a file that is no text, not UTF-8 or with a NUL byte, and a link or a submodule where a file goes, which have no
  line.

A thing with one of these problems is still used, and the problem shows on it:

- a product that names nothing: `product names 999-x, which is no product`; the thing shows under no product;
- a name in `children`, `blocked-by` or `issues` that leads nowhere: `blocked-by names 99-x, which is no issue`,
  followed by `: a reference holds the whole name, as 2-another-valid-issue` when a single issue has the id or the
  words it holds; it shows as not found and blocks nothing;
- a name twice in one list: `children names 13-x twice; it counts once, at its first place`;
- a pull request in another form: `"#136" is no pull request in the form owner/repo#N`.

These are problems of the repository, which have no line, and CoDuck leaves them alone:

- a file whose name follows no rule, as `notes.md`, `007.md` or `99.comments.md`;
- a folder inside one of the three folders, in which CoDuck reads nothing, an empty one too; a new file never takes
  the name of such a folder;
- `products`, `projects` or `issues` that is no folder: that kind reads as empty, and every change that would write
  one is refused;
- a review ref this version cannot read, which every read and write of that review refuses with the same words,
  while the other reviews are listed and read as ever.

No problem at all, only what shows on the thing: a review that is not here, a label its product does not offer, a
loop, two files with one id, a product without a header, and a closed holder with open parts.

### How comments are kept

The comments on an issue are the ref `refs/coduck/comments/issues/NAME` of the state repository, and those on a
project `refs/coduck/comments/projects/NAME`, NAME being the name of the thing's file without `.md`. Nothing of them
is on `main`: a comment changes no file, moves no `version`, and is no change of the thing in its history; it is the
thing's latest activity.

- The tree of each commit of the ref holds `comments.json`, `{"format": 3, "kind": "issue", "name": NAME}`, with
  `project` for a project, and one log per thread, `threads/ID.jsonl`, ID being eight hex digits, one event per line:
  `open`, `message` with its `body`, `resolve`, `reopen`, `mirror` and `edit`. Every event has `author`, `role`,
  `reviewer` or `agent`, and `at`, and one that a command posted for the reviewer has `through`. The opening of a
  thread on lines also holds its `anchor`, `{"path", "side": "new", "startLine", "endLine", "blob"}`, `blob` being
  the id git gives the text of the file it was written on as a blob, or, for a thread written before format 2,
  `commit`, the commit of `main` it was written at; the lines it was written on, `lines`; and, when it was opened on
  words the reader selected, `quote`. The package ships the JSON Schemas of both files under
  `coduck/stored/comments/3/`, and those of formats 1 and 2 under `coduck/stored/comments/1/` and
  `coduck/stored/comments/2/`; `coduck state migrate` brings a ref of format 1 or 2 to format 3 (see [The step to
  format 9](#the-step-to-format-9)).
- From format 3 a `message` holds `id`, eight hex digits that no other message of the comments has. A message
  written before has none and is named by its place among the messages of its thread, `#1` for the first. An
  `edit` changes an earlier message of its thread, which it names in `message` by that id: it holds `body`, the
  message's new text, `comment`, or both. So the log of a thread still only grows, and the earlier texts of a
  message stay in it. `comment` is the address of the comment that the twin of the issue holds of the message, one
  run of characters without white space that CoDuck keeps as it is given and never takes apart; a message holds it
  from the start when it arrived from the twin, and gets it by an `edit` once the message was posted there. A
  message without one has not been posted. A `mirror` marks its thread as the mirrored thread of the issue.
- **The mirrored thread** is the one thread of an issue that holds a `mirror` event. The mark lands only on a
  thread of an issue that has a twin, a `twin` in the header of its file on `main` of the form `OWNER/NAME#N`,
  while no other thread of the issue carries it, and never on a thread on lines or on a resolved one; made again on
  the thread that carries it, it writes nothing. Six things are refused: a resolve of a mirrored thread (`thread ID
  of issue NAME is mirrored, and a mirrored thread does not resolve`); a mark on a thread on lines (`... is on
  lines of its text, and a thread on lines is not mirrored`); a mark on a resolved thread (`... is resolved; open
  it again before it is mirrored`); a second marked thread (`thread ID of issue NAME is mirrored already, and an
  issue has one mirrored thread`); a mark on a thread of an issue that has no twin (`issue NAME has no twin, so no
  thread of it is mirrored`), which is what a project always answers; and a message in the mirrored thread of an
  issue that has no twin (`issue NAME has no twin, so its mirrored thread ID takes no message`). Where `twin` is
  emptied, the thread keeps its mark and its messages. A message over the limit that GitHub names for a comment
  is refused where it is written: GitHub says that a comment holds no more than 65536 characters, so a longer
  message is refused as a reply in the mirrored
  thread (`thread ID of issue NAME is mirrored, and a mirrored thread takes no message of more than 65536
  characters, since GitHub says that a comment holds no more: this one holds N`) and as the first message of a
  thread that
  starts as the mirrored one, and the mark is refused on a thread that holds such a message without the address of
  a comment (`thread ID of issue NAME holds a message of N characters, and a mirrored thread takes ...`). That is
  checked when the message or the mark is written and by no replay, every other thread takes a message of any
  length, and a comment that arrives, or an edit of one, is never refused for its length. The mark is the
  reviewer's, made on the page: a command, and
  a command that writes for the reviewer, is refused with `a thread is marked as mirrored by the reviewer alone, in
  the page: no command starts a mirrored thread`.
- **What the GitHub sync writes there.** Two actions have no command and no route, and are made by the code that
  brings in what the twin holds. A comment that arrives is one commit `receive comment on issue NAME`: a `message`
  with the comment's text and its address, under the name and at the time the comment was written under, on the
  agent's side, in the mirrored thread; where the issue has none it opens that thread, whose `open` and `mirror`
  bear that name and time too. It lands only while no message of the thread holds that address, and otherwise
  writes nothing, so a comment that two machines bring in ends as one message. An edit is one commit `edit message
  ID in thread ID of issue NAME`; it needs its thread and its message alone. An address is one message's: an edit
  gives its message no address that another message of the thread holds, so with a new text beside such an address
  it changes the text alone, and it writes nothing where it changes nothing. The view gives the messages of the
  mirrored thread in the order of their times; that order is the reader's alone, and who a thread waits on and the
  number of a message in its address are read from the log. Where two instances write the mirrored thread of one
  issue at once, the one whose writes are replayed keeps to the thread marked on the other: a comment that had
  opened a thread on it lands in that mirrored thread, the thread it had opened is not built, and what the instance
  wrote next in that thread is held back as every write to a thread whose opening did not land, to be dropped; a
  comment among it, brought in again, lands in the mirrored thread, since no message holds its address.
- Every write is one commit on the ref, the first with no parent, set on the condition of the ref's old value and
  made again when another writer moved it first, so a thread's log only grows and no comment is lost. Its message
  names the action, as `comment on issue 448-keep-the-anchor`, `reply to thread 5be07d21 of issue
  448-keep-the-anchor`, `resolve thread ...`, `reopen thread ...` or `mirror thread ...`, with the trailers `Role`,
  `Through` for a message posted for the reviewer, and `Coduck`. Its author is the name of whoever wrote, with an
  empty email, the
  names being read as for a change on `main`.
- A comment needs the thing's file on `main`, whether CoDuck can read that file or not. A thread is on the whole
  thing or on lines of its file, counted from 1 over the whole file, the header included, as `coduck state problems`
  counts them. A thread on lines follows them through `main` as a review's thread follows its branch, by git's plain
  line diff: it has a position while they are unchanged, and is outdated once one of them changes, with a place
  where the diff put them, or none.
- The comments of a thing whose file is gone from `main` show nowhere; the ref stays, and they show again when the
  file comes back.
- A comments ref that this version cannot read is refused as a whole and repaired by nothing: one whose newest commit
  holds anything but `comments.json` and logs of threads, a file there that is no plain file, a `comments.json` that
  is not exactly the record of its thing in format 3, a ref of format 2 that `coduck state migrate` has not brought
  on among them, or a line of a log that is no event of format 3. Every read of
  its comments, every write to it and every command on it then refuse, with `the comments ref REF holds what this
  version cannot read:` and the reason, and the counts of comments leave it out.

### Attached files

A picture or another file belongs to a product, a project, an issue or a review as an attached file: a plain file on
`main` of the state repository at `assets/FOLDER/NAME/FILE`, FOLDER being `products`, `projects`, `issues` or
`reviews` and NAME the thing's full name; a review named by its branch keeps its files at `assets/branches/` and the
path of its ref after `refs/coduck/branches/`, as `assets/branches/2-pond/feature/fix-null-arrays/@2/shot.png`, so
that no folder of one review is a file of another. The address of such a file is that path after `/`, each segment
percent-encoded, so that a branch that holds `#` keeps its meaning:
`/assets/branches/2-pond/feature/fix-null-arrays/%402/shot.png`. The path alone ties a file to its thing. The page
attaches files to the texts it writes, and the verb `attach` of each thing from the command line, as
`coduck issue attach ISSUE FILE` (see [Attaching a file](#attaching-a-file)).

- **Who takes files.** A product, a project and an issue take files while their file is on `main`, whether CoDuck
  can read it or not, and a review while its ref is there, read or not. A file named by no rule, as
  `issues/notes.md`, is no thing and takes none. A review's files are on `main`, not in its ref, so that a link to
  one works whatever the ref holds.
- **The commit.** An attach is one commit on `main` that adds the one file and changes nothing else, an entry of
  the log of actions that holds the file's bytes, so that a replay reads no file. Its message is `attach FILE
  to KIND NAME`, as `attach crash.png to issue 12-the-board-forgets-its-filter`, with the trailers `Action`, `Role`,
  `reviewer` from the page and `agent` from the command, and `Coduck`; its author is the name of whoever attached.
  Replayed on a `main` that moved, it keeps the name its link was handed out for: it lands while no file of the
  thing's folder holds that name in any case, also where the same bytes stand there under another name, changes
  nothing where the file of that name holds the same bytes, and is held back, "issue NAME holds another file named
  FILE already", where it holds other bytes.
- **The names.** A stored name is 1 to 100 characters of `a` to `z` and `0` to `9`, with single dots and hyphens
  between them. A given name is made into one: what follows its last slash or backslash is split at its last dot
  that has a character before it into a stem and a suffix, both in lower case without their accents; in the stem
  each run of other characters becomes one hyphen, but a lone dot stays, and its ends are trimmed of dots and
  hyphens, then it is cut to 80 characters and trimmed again; the suffix keeps its letters and digits, at most 10.
  So `My Report (final).PDF` is `my-report-final.pdf`, `Café menu.JPG` is `cafe-menu.jpg`, `.env` is `env` and
  `../../x.txt` is `x.txt`. An empty stem is `file`, or `pasted` for a file given without a name, which takes the
  suffix of its type where that is `image/png`, `image/jpeg` (`jpg`), `image/gif` or `image/webp`.
- **No two of one name.** A name that a file of the thing's folder holds in any case becomes `STEM-2.SUFFIX`, then
  `-3` and on, the first that none holds; nothing is ever overwritten. Bytes that a file of the folder holds
  already under a stored name attach nothing: no commit is made, and the answer is that file.
- **The limit.** A file holds 1 to 5,242,880 bytes (5 MB): one of exactly that many is taken, one byte more is
  refused, and so is an empty file.
- **Nothing attached is ever deleted.** CoDuck never changes, renames, moves or deletes a file under `assets/`.
  Replacing one is a new file and a changed link in the text; removing one takes the link out of the text, and the
  file stays. Every byte attached stays in the history of `main` for good: in the state repository, on its remote,
  in every clone of it and in each backup bundle, which is written whole each run. Nothing shrinks it, since CoDuck
  deletes nothing, its pusher never forces, and the state repository refuses a push that moves `main` back. Two
  hundred screenshots of 300 KB are 60 MB; two hundred files at the limit are 1 GB. So attach no secret and no
  large data.
- **In a text.** A link to a file attached is its path from the root of the state repository,
  `/assets/FOLDER/NAME/FILE`, as `![crash.png](/assets/issues/12-the-board-forgets-its-filter/crash.png)` for a
  picture and `[plan.pdf](/assets/projects/1-the-feed/plan.pdf)` for another file: the line that an `attach` of the
  command prints and the upload answers. The server answers at that address (see [The HTTP API](#the-http-api)). In a
  thing's text and its comments, a relative path that resolves there from the thing's file, as
  `../assets/issues/12-the-board-forgets-its-filter/crash.png`, names the file too; in a review's texts a relative
  path keeps naming a file of the branch. A link put into a text or taken out is a change of that text.
- **Attaching in the page.** Every text field of the state repository has a button Attach at its foot:
  the text of a product, a project and an issue; a new comment, a reply and a comment on a passage of an issue or a
  project; and on a review, a thread on lines or on a file as a whole, a reply, the conversation, a drafted thread
  changed, the summary of Post all, the description and a note. Attach opens the browser's file picker. A paste of
  files that carries no text, and a drop of files, attach the same way; a paste that carries text pastes the text,
  so that cells copied from a spreadsheet, which carry a picture of themselves beside their text, paste as text and
  attach nothing. Each file is an upload and a commit of its own. There is no Attach where the text can no longer be
  saved or posted (the description of a finished review and a new thread on one), in the Preview tab of a composer,
  in the editor of a file of the branch, and in the dialogs that make an issue or a project, whose thing has no name
  yet; there a paste or a drop does what the browser does. A finished review still takes messages and notes, so its
  conversation and its notes offer Attach.
- **While a file uploads**, a placeholder stands for it at the caret, `![Uploading crash.png…]()`, one line for each
  file, with ` (2)` and on before the dots while a field holds the same words already. The field can be written in
  meanwhile, Attach used again and the page drawn again around it, but its Save, Comment, Reply or Post stays off,
  and its keys do nothing, until each upload in it has answered: no text is saved or posted with a placeholder in it.
  When the server answers, the placeholder becomes the line the upload answers, and the field's draft and preview
  follow. A refusal takes the placeholder out with the line breaks it came with, keeps every other character, and
  gives the server's words in a note at the foot of the page, as `Not attached: a file attached holds at most
  5,242,880 bytes (5 MB), and this one holds 9,437,184`; the page holds no limit of its own. A text kept while its
  field is not drawn takes the answer all the same: a composer of a review in its Preview tab, whose preview then
  shows the picture, and a comment kept for an issue that the inbox's preview moved away from. When no field and no
  kept text holds the placeholder any more, as after Cancel, the file is attached all the same and the note says
  `Attached crash.png; its place is gone from the text, so no link was put in`.
- **How a file attached shows.** In every text of the state repository and in the previews of those texts, a
  picture attached that is written as an image, `![...](...)`, and whose name ends in `.png`, `.jpg`, `.jpeg`, `.gif`
  or `.webp`, in any case, shows at most as wide as the text, inside a link that opens it whole in a new tab; where
  the picture already stands in a link, that link stays and the picture opens nothing of its own. Every other file
  attached, an SVG among them, and a picture written as a link, `[...](...)`, is a link that downloads the file, its
  words the link's or the image's alt text; inside another link it is its alt text alone. An image that is no file
  attached shows as before 1.3.0, at its own width. The page never asks whether a file is there: a link to one that
  is not shows as a broken picture with its alt text, or as a link whose download fails. A Markdown file of a
  branch, the view of a linked file and the editor of a file of the branch know no files attached: `/assets/...` is a
  path there as any other.
- **On the remote's web view**, which renders the files on `main`, a thing's text shows its pictures by the same
  path. Comments and a review's texts live in refs and show nowhere there. A web view may show an SVG as a picture
  and a CSV as a page where CoDuck downloads both, and a private remote shows them to its readers alone.
- **Activity.** An attach is the latest activity of its thing, as a comment is: of its issue and of every project whose
  board holds that issue, of its project and of its review, by the newest commit that added a file to the thing's
  folder; a product has no activity. A change of an attached file by hand moves nothing, and an attach moves no
  `changed`, since the thing's file did not change. An attach is no news for `coduck review wait` and no commit on a
  review's ref: it changes no state of the review and ends no approval and no ready signal.
- **The format stays 1.** A CoDuck before 1.3.0 reads, writes and pushes a state repository that holds attached
  files without loss; it shows a picture as broken and a link to one as not in the state repository. Where `assets`
  is no folder, as after a hand commit, every attach is refused with `PATH is not written: assets is no folder`.
  What a hand puts under `assets/` is that hand's: CoDuck serves the plain file at exactly the path asked for and
  says nothing of the rest.

### The commands of the state repository

`coduck issue`, `coduck project` and `coduck product` keep the issues, projects and products of the state
repository and the comments on issues and projects, and `coduck state problems` lists what does not fit there; each
verb is under its thing in [The command](#the-command): [`coduck issue`](#coduck-issue),
[`coduck project`](#coduck-project), [`coduck product`](#coduck-product) and [`coduck state`](#coduck-state). They
run in any folder, need no repo and take no `-r`. FILE is Markdown, or `-` for standard input. Their names are read in
the state repository (see [Names](#names)).

**Naming.** A thing is named in full (`19-wait-never-returns`), by its id (`19`) or by its words
(`wait-never-returns`): the exact name first, then the id, then the words, and the first of the three that fits
anything decides, so `7` names `7.md` beside `7-other-words.md`. When an id or words fit several things, the command
refuses and names them: `issue 21 is the id of 21-a and 21-b; name the issue in full`. Labels, assignees and pull
requests are taken as written. An item that `remove` or `move` takes from a list, and the item that `-b` places
before, are first matched as the list holds them, so that a name that leads nowhere can be taken out. The server
takes names in full alone.

**Every change** prints what the thing holds after it, as `state of issue 448-keep-the-anchor: todo`,
`children of issue 448-keep-the-anchor: 449-a-test, 450-docs` or `issue 19-x has a new text`. A change to what the
thing holds already prints the same line and writes no commit. FILE is read as it is, its line ends kept. It must be
UTF-8 text without a NUL byte, and must not open with a header, also after empty lines: the fields go in the
options. A list that holds an item a header cannot hold as CoDuck writes it, as one that ends in a carriage return,
changes only by taking that item out, and a commit's subject shows a name with a control character as Python writes
it. The FILE of `text` must not open with a heading of level one,
since the title changes with `set`, and neither may the FILE of `new` beside `-t`. Where the file has no title line,
the FILE of `text` holds no heading of level one at all, an empty one too, since it would become the title line. A
title, a label and an assignee are one line that holds more than space, an origin one line without white space, a
state one of those of its kind, a pull request `owner/repo#N`, and a twin `owner/repo#N` with N of 1 or more; a name
a field takes must be the name of a thing of its kind. A refusal says why on standard error and exits 1. A usage
error exits 2: an unknown verb or field, as the `milestone` of an issue, which no command takes, no title and no
FILE, `-b` with a list that keeps no order, and `unset` of another field than the origin of a product or the twin of
an issue.

`-j` on `list`, `inbox`, `show`, `comments` and `state problems` prints the JSON the server answers (see [The HTTP
API](#the-http-api)); the JSON of a list holds the rows its filters keep. A board that nests deeper than the
command prints as JSON, some hundreds of levels, is refused with the route to try instead. The server refuses in
turn a board that nests deeper than it writes as JSON, some thousands of levels.

An agent reports a defect, and triage takes it into a project before issue 12:

```sh
coduck -n diff-session issue new -p coduck -l defect report.md
coduck issue inbox
coduck issue set 447 state todo
coduck project add 2 issues 447 -b 12
```

A project is scoped with issues, one of which is a part of another and one blocked by another:

```sh
coduck project new -p coducks-page -t "Threads follow their lines"
coduck issue new -i 18 -t "Keep the anchor of each thread"
coduck issue new -c 448 -t "A test that rebases the branch mid review"
coduck issue new -i 18 -t "Document how a thread moves"
coduck issue add 450 blocked-by 448
coduck project show 18
```

## Running code blocks

A `sql run` or `python run` block runs only when someone presses Run on it in the page: reading a review, in the
page or with a command, runs nothing, and no command runs a block. The server does the running, with the
permissions of the user it runs as.

Every request about runs, to start, read or stop one, carries the key: the header `X-Coduck-Key` with what
`coduck server key` prints, 64 hex digits of 32 random bytes that the server makes at its first start in `key` in the
state folder, readable by the user alone. The page asks for it once in each browser, the first time someone runs a
block there, and keeps it in the browser's storage. The guard of every other write, the `Host` header and
`X-Coduck: 1`, stops a page of another site; it stops no program on the machine, and running code is what any
account on a shared machine, or an agent kept from the user's files but free to reach localhost, must not be able
to make the server do for it. A request without the key, or with another, is refused with 403. A program that runs
as the user can read the key as it can read anything of the user's; agents are told never to run `coduck server key` or
start a run.

### Running a block in the page

Run is in the head of every runnable block, wherever the page shows one. It runs the block's script: the block
alone, or for a block with a file name every block of its text of the same kind with that name, from the first. It
runs once for each configuration chosen in the block's picker, the control beside Run, and Run names what it runs
on: "Run on 2.0.1", "Run on this branch" for the branch's build or .venv, "Run on NAME" for a run specification,
"Run on 2" for two. The choice holds for every part of the script while the page is open. Before you choose, a SQL
block runs on the DuckDB versions its outputs say they ran on, where they can run here; otherwise, and for Python,
on what you last ran a block of the kind on; else on the newest DuckDB installed, the branch's build or the newest
release for SQL, and on the branch's .venv or the first run specification for Python. The server takes two runs at
once, of all its reviews: the page starts two and queues the rest, which say that they wait for their turn, and a
run that finds both places taken by others waits until one ends and says so.

The picker lists what the server finds, as [What a block runs on](#what-a-block-runs-on) says: for SQL the DuckDB
programs installed on this machine and those built in the branch's worktree, which run at once, the releases, newest
first, which uv fetches the first time, and a field for a version typed by hand; for Python the branch's .venv,
which may build first when its duckdb is an editable install, and the review's run specifications, which uv fetches
the first time. It says the limits a run of the review has, once the page knows the key, and where no scope holds a
run's memory, that DuckDB's own memory setting is its limit. New run specification from this block opens a dialog
with a name, a Python version and the requirements, one per line, filled in from the block: the newest Python uv
has, duckdb pinned to the newest release, and the packages the block imports, Python's own left out. Save keeps the
specification in the review, for everyone in it, and checks it in the picker; Save and run also runs on it.
Change, beside a specification, opens the same dialog, with Remove. Without uv a specification is listed as one
that cannot run, and why. Where nothing can run (no DuckDB installed or built and no uv for SQL, no
.venv and no uv for Python) or where runs are off, the picker says why and what to install, Run says so when you
point at it, and Look again asks the server once more. A Run with nothing to run on starts nothing and says why.

While a run goes, the block shows under its code, for each configuration, its phase in words (waiting for its turn,
fetching through uv, building the branch's duckdb, running, stopping), how long it has taken, the last lines that
part has printed so far, and Cancel. Cancel asks the server to stop the run, and the run shows as stopping until the
server says it ended, which can take ten seconds, five for the script to end and five to learn what it ran on, and
thirty while a build prepares. A run that could not start, or that failed while it prepared, says why, with what it
printed while it prepared, folded when that is long. When the server refuses to say how a run goes, as after a
restart with runs off, the run ends in the page with the server's words; while the server does not answer, the run
says so and the page goes on asking, and a read or a Cancel that has no answer within six seconds counts as not
answered. A start is never sent twice, since the server starts a run before it answers: when its answer takes more
than six seconds, the run says that the server has not answered yet and the page waits for that answer, and a Cancel
pressed meanwhile is sent once the answer names the run. A run that waits for a place ends with the server's words
when the server refuses to list the runs, and one refused as the place freed is tried again. A Cancel refused for
the key is sent again once the key is given. Run on a block whose script runs does nothing. Runs of the review that
this page did not start, as in another tab or before a reload, show under the review's title, with Cancel.

When the runs of one Run have all ended, each part of the script gets one output for each run, in the order of the
picker, written from the header and the text the server gives. Of what a run prints the page keeps text: terminal
escape sequences, as the colours DuckDB's command line program prints in some cases even into a pipe, after `.once`,
in their two byte and their one byte forms and also cut off, and every control character but the tab and the line
ends, are taken out before an output is shown or written; an escape character that begins no sequence goes alone.
The header values a run reports are cleaned the same way. A run in which no part ran, as one cancelled while it
prepared or one that failed to start, gives no output and says why. Where the outputs go depends on where the block
stands:

- In a text being written (a comment, a reply, the summary of Post all, the description or a file in its editor, a
  note in its editor): into the text, after each part of the script, in place of every output that stood there, in
  the line ends the text uses. They go to the block at the place the run started from, and only while its code is
  what ran: when the code changed while it ran, the text stays as it is and the page says so. A part that did not
  run gets an output whose header says why, as the server reports it. Saving, posting or closing the text while its
  block runs, Post all included, stops the run, and the page says that its outputs were not written.
- On a posted comment, a draft, the description or a note: to you alone, under the block, with Discard. An output of
  yours that ran on what a stored output of the block ran on, the same `duckdb` and `python`, says whether it is the
  same as that one, the same text that ended the same way (`exit` and `stopped`). Otherwise it says what differs in
  how the two ended, if anything, and stands compared with it: in the views the stored outputs have where the texts
  differ, and one under the other where only the end does. Under a comment of a thread or of the conversation, Post
  as a reply writes a reply, a draft in Scratch mode, that holds a line saying whose block it ran, every part of the
  script as a runnable block, and your outputs after each, so that the reply stands on its own. Post as a reply and
  Discard stand once for a run, under its first part. A run whose text leaves the page while it goes, as a draft
  posted with Post all or deleted, or a note removed, here or in another tab, is stopped, and the page says so.
- In a rendered Markdown file: to you alone, with Keep as a suggested edit, which makes an edit of the file as the
  file editor would, from the text that editor would open on, with your outputs after the block in place of those
  that stood there, in the file's own line ends. The page never writes a file.

Outputs that are yours alone live in the page's memory and are gone when you reload; the page says so beside them.

In the Write tab of a comment, `Shift` with `Enter` runs the block the caret is in, and its runs show under the text,
since the blocks are drawn only in Preview; elsewhere in the text the keys make a line break. As soon as the text of a
comment holds a runnable block, its foot says that `Shift` with `Enter` runs the block the caret is in, and in the
Write tab the strip under the text has Run for that block, with the picker beside it, named for what it runs on as
Run is everywhere else. It runs the block as the keys do, the same question, key and queue included. With the caret
outside every block the strip says to put the caret in one, and a text without a runnable block shows neither. The
SQL and Python buttons above the text put an empty runnable block at the caret, with the caret inside it. The picker,
the question below and the one for the key open over a dialog that is open, as the note editor or the file editor,
and give it back as it was: its text, its caret and where it was scrolled.

A new comment on lines of the branch's side of a Markdown text, a file in its Diff, Rendered or Split view or the
description, offers Run this code above its text when those lines are a fenced `python` or `sql` block, plain or
marked `run`, or lie inside one; the editor of such a comment drafted offers it too. Removed lines are the merge
base's, so a comment on them offers no copy. Run this code puts a copy of the block's code into the comment, after
what the comment already says and outside a fence it leaves open, as a runnable block of the same kind without a file
name, with the caret in it, so that `Shift` with `Enter` runs it there. When the comment holds such a block with that
code already, it puts the caret in that one instead. The copy is in the comment only: the file or the description
does not change.

A comment of yours that starts a thread on a Markdown file or the description, as you write it, in its draft and once
posted, holds the review author's code in every block whose kind and code are those of a fenced block that the text
holds now on the branch, one whose first word is `python` or `sql` whatever follows it, as every text of the branch is
the author's. Such a block asks before its first run as the block of the text would, wherever the comment's lines are
and whether or not they have changed since; every other block of the comment is yours and asks nothing, a copy whose
code you changed among them, and so are your replies. A copy asks as long as the text still holds a block with that
code. On a Markdown file that did not load, every block of such a comment asks, until the file loads.

A suggestion is a change of lines and never runs, also when a block in it is marked `run`, since the page shows it as
lines that change and not as Markdown; a comment that holds such a block in a suggestion says so, and names Run this
code where the comment offers it.

Before the first run of a block that someone else wrote (an agent's comment or note, a file of the branch, the
description), the page asks, shows the code, and says that it runs on this machine as you, with your own
permissions. Code in the branch's own texts, its files and the description, counts as the review's author's, whoever
committed it, so the branch takes one question in a review. Such a text opened for editing, in the file editor, the
description editor or the note editor, holds that author's code until you change it: a block whose code differs from
every block of the text the editor was opened on is yours, and a block that is as one of them stays the code of
whoever the text was by when the editor opened. Both hold whatever became of the text in the review since: changed
by someone else, by you in another tab, or removed. A draft of the description, shown under it, holds that author's
code where a block is as one of the description as it is now. The answer holds for that author in that review and is
kept in the browser's storage, and it runs the code the question showed: when the block changed while the question
was open, it is asked again for what is there now. The first run in a browser asks for the key that `coduck server key`
prints and keeps it in the browser's storage, in small letters however it was typed; a key the server refuses asks
again. Until a run asks for it, nothing of the page needs the key.

### What a block runs on

The page offers what the server finds for the review. CoDuck installs nothing and keeps no environment of its
own:

- SQL on each DuckDB command line program installed as `~/.duckdb/cli/VERSION/duckdb`.
- SQL on a released version from 1.5.0 on, or on a version typed by hand, which uv fetches as the PyPI package
  `duckdb-cli` the first time it is used and keeps in its cache, when `uv` is on the server's path.
- SQL on each `duckdb` program built in a folder under `build/` of the worktree of the review's clone that has the
  review's branch checked out, such as `build/release/duckdb`. While the clone is missing there is no such worktree,
  and a run of the review is refused.
- Python in that worktree's `.venv`, when it has one. Its duckdb is imported once before the script runs, so that
  an editable install that rebuilds the client on import builds while the run prepares.
- Python on one of the review's run specifications, through uv.

Without `uv` only what is installed or built is offered to run on; the picker still lists the review's run
specifications, as ones that cannot run without it. DuckDB extensions are not managed: a block says `INSTALL` and
`LOAD` itself.

### Run specifications

A run specification is a name, a Python version and a list of requirements as pip reads them, such as
`duckdb==2.0.1` and `pandas>=2`. Anyone in the review makes, changes and removes one in the page; no command writes
one. Its name is how the page lists it where one runs, and it never appears in an output. It is a file of its own
in the review, written like a note, but it moves nothing: it changes no state, is new for no one, wakes no waiting
author and does not move the review's activity. `coduck review show -j` carries the review's specifications as `specs`.

- The name is one line of at most 64 characters, and not all white space.
- The Python version is `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`, such as `3.12` or `3.12.3`.
- At most 50 requirements, each a line of at most 200 characters without white space at either end; an option,
  which starts with `-`, and a comment, which starts with `#`, are refused.

A run on a specification has uv make the environment from a script whose header names the Python version and the
requirements (PEP 723). uv keeps it in its cache, and fetches what its cache lacks.

### How a run goes

A run is one script: a block alone, or the blocks of one Markdown text that are of one kind, SQL or Python, and carry
the same file name, in the order they stand. First it prepares, without a limit, since a build needs the machine's
resources: a release or a specification is fetched through uv, and the branch's `.venv` imports duckdb once. Before
the script, CoDuck asks a DuckDB program for its help, to learn whether it knows `-no-agent`; after it, where the
run could not measure them, for its version, or the interpreter for its own. Each such question, like every step of
preparing, is a process group of its own, and a question has 30 seconds. Cancel stops a question before the script.
The question after it is asked also after a Cancel, so that a cancelled run says what it ran on as one a limit
stopped does. After a Cancel it has five seconds, from the Cancel or from its own start when the Cancel came first,
and is killed when they are over; it changes neither the time nor the reason of the stop. Then the script runs:

- In a new folder of its own as its working directory, removed when the run ends. The folders of runs are in the
  state folder, under `runs/`, which the server makes for the user alone, and not in the machine's shared temporary
  folder, where another account could plant a link that the removal would follow into the user's own folders, and
  where on some machines what a query writes would take memory. Each server keeps the folders of its runs in a
  folder of its own beside a lock that it holds while it lives; when a server starts, it removes what no living
  server holds and any link it finds there. When `runs/` cannot be made, or is no folder of the user's that nobody
  else can enter, or the key cannot be had, runs are off: `runtimes` says why, every request about runs is refused
  with that reason, and the review server serves all the same. The server looks at the folder and the key when it
  starts, so a fix, as a `chmod`, takes effect when it starts again, and the reason says so.
- With a small environment: `HOME`, `PATH` and the locale `C.UTF-8`, and nothing else of the server's, so that no
  variable around the server changes what a program prints. DuckDB 2.0's command line program prints for an AI
  agent when it sees an agent's variables; it is also started with `-no-agent`, which a program that knows that
  option gets.
- With the user's permissions and the network as it is: a block can read and write every file the user can, run
  programs and reach the network. The limits guard a shared machine against accidents, not against a block
  written to do harm.
- Within limits that hold for its whole process group: the time limit `coduck.runseconds` (60 seconds), the memory limit
  `coduck.runmemory` (4G), the disk limit `coduck.rundisk` (4G) on what it writes into its folder, counted as the blocks
  allocated to it, links not followed, and looked at twice a second, since DuckDB puts there what does not fit in its
  memory, at most 256 processes and threads, and 64 KiB of output kept per part; the rest of the output is counted and
  dropped, and the output says how many bytes. Where systemd runs a manager for the user, the script runs in a scope of
  the user's own (`systemd-run`) with that memory, those processes and four CPUs, from which DuckDB takes its own memory
  limit and number of threads. The end of a run kills whatever is left in the scope, also a process that left its
  process group or ignores being asked to end, so a run always ends and gives its place back. Elsewhere the time, disk
  and output limits hold, and DuckDB's own memory setting is the limit. A program that crashes writes no core dump.
- A run that a limit ended says which one in the part it stopped: `time limit 60 s`, `memory limit 4 GB`, when the
  scope says the kernel killed it for its memory, or `disk limit 4 GB`; Cancel says `cancelled at 8 s`, the time
  since the script started. Cancel and a limit ask the whole process group, and the scope, to end, and kill them
  after a grace period of five seconds, thirty while a `.venv` builds, that holds until the last process of the
  group has ended, not only the first. A program that closes its outputs is watched all the same until it ends.

SQL runs in one process of the DuckDB program, with the whole script as its input at once, the parts in order, as
if they were typed one after the other. After each part CoDuck adds a line that ends a statement the part left
open, and lines that have the program print a line of CoDuck's own to tell the parts' outputs apart; only a whole
line that is exactly that line counts, and the line break before it is CoDuck's too. CoDuck parses no SQL, and
reads how the parts went from those lines alone. A part ends inside a string or a comment, and so swallows the
lines after it, until the string or comment ends: when a later line of CoDuck's comes, what came until it is shown
under the first of the parts that swallowed theirs, and each part between says that its output could not be told
apart. When the program ends and no later line of CoDuck's came, the parts after the last one it reached say `not
run, the program ended in part N`: so it is after `.quit`, `.exit N` or an error after `.bail on`, and also when a
string or a comment that a part opened swallowed everything to the end of the input. The program goes on after an
error, as it does with piped input, and its exit status is that of the whole input. Measuring first sets the
program's output back to its standard output, so that a part that leaves `.output FILE` or `.once FILE` on never
gets CoDuck's own lines as its output.

Python runs in a driver that ships with CoDuck, in the interpreter of the `.venv` or of the specification's
environment. The script is written into the run's folder under its file name, `block.py` for a block alone, and
runs as the module `__main__` with `__file__` naming it, as `python FILE` would run it: a function defined in it
can be pickled, `multiprocessing` can start processes from it, and tracebacks show its lines. The file is parsed
once as a whole, so a syntax error anywhere keeps it from running; each part then runs the statements that start in
it, compiled with the file's own `from __future__` imports, and line numbers count through the file. An exception
that is not caught ends the file, so the parts after it are not run and say so. Each part's standard output and
error go to a pipe of the part's own, so nothing is guessed: output goes under the part during which it is written,
so a thread that part 1 started and that prints during part 2 prints under part 2, and what the program prints
after its last part, at its exit and from its threads, goes under the last part that ran.

After the last part the run measures what it ran on: for SQL `PRAGMA version` and the extensions loaded beyond
the built in ones, for Python the interpreter's version, duckdb's version and source id when the script loaded it,
and the packages the script loaded. Where the script swallowed the measuring lines or ended before them, the
program's own `-version`, or the interpreter's version, stands in. A failure while measuring is the run's `error`
and leaves the parts' outputs and headers as they were.

At most two runs go at once; a third is refused, and so is a run while the server stops. A run lives in the
server's memory and nowhere else: nothing of it is written to git, and its folder is removed when it ends. The
server keeps the last twenty runs that ended for the page to read, until it stops; a server that restarts forgets
the runs that were going and those it kept. A server that stops, on Ctrl-C or when its service stops, first stops
every run it has.

## Settings

CoDuck has six settings, all git configuration keys, and reads them in one place: the git configuration of the state
repository, with git's own layering, so that each can be set in the state repository, for a user or for a machine,
the state repository's own configuration winning over the user's and the user's over the machine's, and a setting in
git's environment winning over all of them. The configuration of a clone, or of the folder a command runs in, is
never read, so that every command and the server read the same names and limits wherever they run. Before the state
repository exists, only the user's and the machine's are read. CoDuck reads one environment variable of its own,
`CODUCK_STATE_HOME`, below.

- `coduck.webuser`: the name the page writes as. It defaults to git's `user.name`, and the server refuses to
  start when neither is set, and then says to set `coduck.webuser`.
- `coduck.cliuser`: the name a command writes as when its `-n` gives none. It defaults to `agent`.
- `coduck.runseconds`: how long the running phase of a run may take, in whole seconds from 1 to 86400. It
  defaults to 60.
- `coduck.runmemory`: how much memory a run may take: a number of bytes, or a number followed by `K`, `M`, `G` or
  `T` (powers of 1024). A `B` may end either form, and the letters may be small or capital, as in `4G`, `512m`,
  `2048KB` or `1073741824`. The number has one to twelve digits and is not 0. It defaults to `4G`, and holds where a
  scope holds the run.
- `coduck.rundisk`: how much a run may write into its folder, in the form of `coduck.runmemory` and `4G` by default.
  The run is stopped when the blocks allocated to what it wrote pass it, and its header says `disk limit` and the
  limit in force, as `disk limit 4 GB`.
- `coduck.skillpath`: a file that `coduck upgrade` writes the skill of the new version to, a `~` at its start being
  the home folder. It may be set more than once, one file each, and has no default: with none set, the upgrade
  writes no skill and says how to set one (see [Upgrading](#upgrading)).

The server reads the three limits at each run, the same for every review, and refuses a run, naming the setting,
while any of them holds something else than it takes.

```sh
git -C ~/.local/state/coduck/state.git config coduck.webuser Ada
```

A name is one line that git stores as given: not empty, no `<` or `>`, and no white space, control character or one of
`,:;"'\` at either end; a name that `-n` gives too. The two names must differ, ignoring case: the server and every
command but `review list`, `issue list`, `issue inbox`, `issue show`, `issue comments`, `project list`, `project show`,
`project comments`, `product list`, `product show`, `server key`, `state list`, `state folder`, `state switch`, `state
join`, `state remote show`, `state remote set`, `state remote remove`, `state backup`, `state migrate`, `state
problems`, `held list`, `held retry`, `held drop`, `link`, `changes`, `skill`, `docs`, `version`, `upgrade`, `gh pr
link`, `gh pr watch`, `gh sync show`, `gh sync status`, `gh sync diff`, `gh sync take`, `gh sync retry`, `gh sync log`,
`gh sync retire`, `herdr marks watch`, `herdr marks once` and `herdr marks line`, which read no names (`issue show` and
`project show` read them with `-u`, and `state migrate` for a review in format 1 alone), refuse to run when they are
equal, since one thread could then show the same name on both sides. For the same reason a command refuses a name from
`-n` that is the reviewer's (see [Names](#names)). `gh sync new` and `gh sync list` read the names only for a sync
config for CoDuck, `list` only with ISSUE, so a machine that syncs files alone runs them whatever the names are.

The remote of the state repository is no setting of CoDuck's: it is git's own key `remote.origin.url` in the state
repository's own configuration, read from that file alone; see [The remote of the state
repository](#the-remote-of-the-state-repository).

A review records the side of every write, so a change of `coduck.webuser` changes nothing in the reviews that
exist: what the reviewer wrote under the old name stays the reviewer's, and what the page writes from then on
carries the new name.

### Where the state folder is

The state folder holds every state repository of the machine, with what the machine keeps beside them. Every command,
the server and `deploy/backup.sh` find it the same way, before they read any setting of a state repository:

1. the folder that `CODUCK_STATE_HOME` names, for one process and those it starts, as a test or a scratch run;
2. else the key `folder` of the table `[state]` in CoDuck's config file, `$XDG_CONFIG_HOME/coduck/config.toml`, else
   `~/.config/coduck/config.toml`, for every process of the user, the service among them;
3. else `$XDG_STATE_HOME/coduck`, else `~/.local/state/coduck`.

```toml
[state]
folder = "/srv/coduck"
```

Both name an absolute path, the key with a `~` at its start for the home folder; anything else is refused, naming it,
and so are a `state` that is no table and a config file that cannot be read or is no TOML, by every command. The config
file configures the program on this machine, never what is written into the data, which the settings above say; a key or
a table it does not know is left alone. The config file wins over `XDG_STATE_HOME`, which many setups set for other
programs, so a scratch run that must not touch the real state sets `CODUCK_STATE_HOME`. `coduck state folder` prints the
folder, and with `-j` also where it came from: `env`, `config` or `default`. A command and the server find the folder
once, as they start, and keep it until they end: a change of the config file reaches the next command and the next start
of the server, and a file that is no TOML for a moment, while it is saved, stops no server that runs. To move an
existing state folder, stop the server, move the folder, set the key and start the server again; and take
`deploy/backup.sh` of this version or a later one, since an older copy looks in the default folder alone, finds nothing
to back up there and says so with no failure.

## How a review is stored

A review is the ref `refs/coduck/branches/PRODUCT/BRANCH/@N` of the state repository, or `refs/coduck/reviews/NAME`
for one opened before 1.5.0 (see [How a review is named](#how-a-review-is-named)), a chain of commits, and every
write to it is
one new commit on the ref, set on the condition of the ref's old value and made again when another writer moved it
first. Nothing of a review is in its clone: the clone holds the branch, and the review names the commits of the
branch as text alone, in its trailers and anchors, so that its chain holds no object of the clone. The tree of each
commit holds `review.json`, the record of the review, `PR.md`, the description, a log per thread under `threads/`, one
event per line, the pending edits under `edits/`, and a file per note under `notes/`: its author and side, when it
was added, its place in the order the notes were added, its Markdown and, once it was changed, who changed it, on
which side and when, and a file per run specification under `specs/`: its name, Python version and requirements,
who made it, when and in which place of their order, and once it was changed, who changed it and when. The
conversation's log also holds the ready signals, the marks needs input and the changes of the product and the
labels. Each commit's message names the action on its first line, as `ACTION by NAME`, the opening as `open review
NAME by AUTHOR`; below it one line of JSON, `{"over": {...}}`, what the action was made over, a text by the id git
gives it as a blob, for a reader of the history, which CoDuck never reads back; and as trailers below that the span
the review records after the commit, its head and merge base (`Head`, `Merge-Base`, read from `review.json` and never
from a clone), the action's id, 32 hex digits made once for the write (`Action`), the side that wrote it (`Role`,
`reviewer` or `agent`), for a message a command posted for the reviewer the name it was posted through (`Through`),
and the version of CoDuck that wrote it (`Coduck`; `Redline` on a commit written through format 5, when CoDuck had
that name). A commit written before 1.5.0 has no `Action` and no line of JSON, and its `Head` and `Merge-Base` name
the span its clone gave then. Every commit CoDuck writes on `main` and on a ref of comments carries the line of JSON
and the `Action` trailer too. Each event records its author and its side as
`author` and `role`, and a message, the opening of a thread and the mark needs input that a command posted for the
reviewer the name they were posted through as `through`.

`review.json` holds `format`, the number of the form the review is stored in. This version writes and reads format
9, a record such as this one:

```json
{
  "format": 9,
  "reviewers": [],
  "product": "3-coduck",
  "labels": ["page", "backport"],
  "origin": "https://example.test/team/coduck.git",
  "found": {"url": "https://example.test/team/coduck.git"},
  "branch": "split-height",
  "base": "main",
  "baseRemote": "https://example.test/team/coduck.git",
  "head": "5d41402abc4b2a76b9719d911017c592ae24c3f1",
  "mergeBase": "7c4a8d09ca3762af61e59520943dc26494f8941b",
  "remote": {"url": "https://example.test/team/coduck.git", "branch": "split-height"},
  "title": "Keep the split as tall as its column",
  "author": "split-session",
  "opened": "2026-12-04T10:00:00+00:00",
  "state": "open"
}
```

The record names nothing that is a fact of one machine, since it is pushed: no path of a clone, no full ref and no
name of a clone's remote. Which clone of a machine holds a review's code is kept on that machine, in its registry of
clones.

- `format`, `reviewers`, `product`, `branch`, `base`, `head`, `mergeBase`, `title`, `author`, `opened` and `state`
  are needed.
  `reviewers` holds the names a migration from format 1 took for the reviewer's, and is empty for a review opened
  since. The state is `open` or `done`, or `merged` or `closed` for a review an older version finished so; a
  finished review also holds when it finished, `finished`, and the merge base and head it covered, as `doneBase` and
  `doneHead`, as `mergedBase` and `mergedHead` beside its `mergeCommit` for a merged one, or as `closedBase` and
  `closedHead`.
- `product`: the name of a product of the state repository, in full. It may name a product whose file is gone, and
  the review then shows "no such product".
- `labels`: its labels, each one line, no two equal; left out when there are none.
- `origin`: the URL of the clone's remote `origin` when the review opened, an address with a scheme without its user,
  password, query and fragment, and the short form of an ssh address, as `git@example.test:team/tool.git`, whole;
  shown, never read for a decision.
- `found`: how the product was found at the opening, the URL of the clone's remote that fitted the product's origin,
  kept as `origin` is; left out when `-p` named the product or a migration's map gave it, and never changed after.
- `base`: the branch the review compares its branch with, by its name, as `main` or `release/1.5`, never a full ref:
  a branch of the remote that `baseRemote` names, or, without it, a local branch of the clone, as for a review
  stacked on another branch.
- `baseRemote`: the URL of the remote whose branch the base is, kept as `origin` is; left out for a local branch.
- `head` and `mergeBase`: the span the review recorded, the head of its branch and its merge base with the base, each
  a commit's id or null.
- `remote`: the remote the review names for the ready signal, its URL, kept as `origin` is, and the branch's name
  there; left out until it is known.
- `formerly`: on a review that a migration brought in, its name of before, as `coduck/4`.

The opening of a thread holds its anchor in one of three forms:

- lines of a file: `{"path", "side", "startLine", "endLine", "commit"}`, with the lines it was written on as `lines`;
- lines of the description: `{"side": "new", "startLine", "endLine", "blob"}`, with `lines`, `blob` being the id
  git gives the text of the description the thread was written on as a blob; a thread written before format 9 names
  the `commit` that held that text instead, and keeps it;
- a file as a whole: `{"path", "side", "commit"}`, with no lines. On the side `new`, `commit` is the branch head the
  thread was written on, or one of its ancestors, which holds a file at `path`; on the side `old`, it is the merge
  base, which holds the file, while the head does not: a file the branch deletes.

Besides the events of a thread and of the conversation that format 7 had, the conversation takes two more:
`product`, `{"type", "author", "role", "at", "from", "to"}`, the names of the product before and after, and
`labels`, `{"type", "author", "role", "at", "added", "removed"}`, the labels added and those taken out, at least one
of the two, each left out when empty. The event `project` of the older formats stays valid in a log, since a log
only grows, and is never written again. The actions `product`, `labels` and `register` change no state, are news for
no one and end no approval; a change of the product or the labels moves the review's last activity, and `register`
does not.

In format 9 a message carries `id`, eight hex digits made once with it, and an `apply` names the message whose
suggestion it applied by that id; a change of base, `base`, names `from` and `to` by their branch names, with
`fromRemote` and `toRemote`, the URL of the remote, where a remote's branch is meant. A log only grows, so what was
written before format 9 stays as it was there: a message without an id, an `apply` that names its message by its
place among the thread's messages, from 0, and a change of base between two full refs.

The package ships a JSON Schema (draft 2020-12) for each format, under `coduck/schema/<format>/` in the installed
package and `src/coduck/schema/` in its source: `review.schema.json` for `review.json`, `event.schema.json` for one
line of a thread's log, `edit.schema.json` for the record of an edit, from format 3 `note.schema.json` for a note,
and from format 5 `spec.schema.json` for a run specification. The schemas of formats 6 to 9 are strict: they name
every field and allow no other, and allow `through` only beside the role `reviewer`. Formats 1 to 7 are those that
versions before 1.0.0 wrote, which kept each review in its clone as the ref `refs/coduck/<number>`, and through
format 5, when CoDuck was named redline, as `refs/redline/<number>`; their schemas say what those versions could
write, for a reader of an old bundle.

A version reads one format. A review ref of the state repository in another is no review this version reads: every
command and the server refuse it, as `review NAME is in format 8, which this version of CoDuck does not read`, or
`is in format 10, written by a newer CoDuck`, and so does a ref whose name follows no rule or whose commit holds no
`review.json`. The list shows each as a line of its own and lists every other review, and `coduck state problems` names
each, in the group `review`. A review of format 8, which versions 1.0.0 to 1.4 wrote, `coduck state migrate` brings to
format 9; see [The step to format 9](#the-step-to-format-9).

## Moving in from before 1.0.0

`coduck state migrate [-m FILE]` brings into the state repository every review that a clone still keeps from a version
before 1.0.0, which kept each review in the clone of its branch as the ref `refs/coduck/N`, named `REPO/N`. It reads the
clones of the list of repos that those versions registered, `repos` in the state folder, where git reads a repository,
and the repo it runs in, when it runs in one; a path where git reads none is passed over, with `passed over PATH: git
reads no repository there`. Run it from a folder inside no git repository when you want the list's clones alone. Moving
in never pushes, and fetches from no remote: it fetches the objects of the reviews from the clones' paths and stores no
ref of theirs. It reads no name, but for a review in format 1. Its steps, in this order, after which, unless it refused
anything, it takes [the step to format 9](#the-step-to-format-9):

1. When the state folder of the versions named redline, `~/.local/state/redline/`, is there, it takes over its list
   of registered repos and its drafts and removes the folder, and says `took over the registered repos and the
   drafts of PATH`; a repo whose name the list holds for another path, and a file of drafts whose name the folder
   holds already, give way, each named in a line that starts with `left behind`. The key, what the browser kept for
   the page under the old name, and the settings `redline.webuser` and `redline.cliuser` are not taken over.
2. In each clone it brings every review in a format older than 7 to format 7, with one commit per step on the
   review's own ref, named `migrate`, and moves a review under `refs/redline/N` to `refs/coduck/N`, all the reviews
   of a clone in one git transaction. The step to format 2 records the reviewer's name in `reviewers`, as the setting
   `coduck.webuser` (or git's `user.name`) gives it when the migration runs, so that every older write whose author
   has that name counts as the reviewer's; the step to format 3 turns the note that a done review was marked done
   with into a note. A refusal here names the clone, `cannot migrate the reviews of REPO: WORDS`, and the run stops
   before anything is written into the state repository.
3. It plans, reading alone: for each review its name, its product, its projects and the issues of its branch, as
   below. Refused before anything is written, each in its own words: a review in no format it knows, or whose record
   lacks what format 7 gives every review; a review that gets no product, as `review tool/3 gets no product: no
   product has an origin that is a remote of its clone, and the map names none for it`; two refs of one review,
   opened by one commit; two reviews that would get one name, or a name that a review of the state repository opened
   by another commit holds; a project name that is the words of two projects of the state repository; an epic that
   names no project, of a review that has none; an epic or task file that cannot be read.
4. It writes everything into the state repository in one git transaction: each review's ref, with its whole chain
   copied from its clone and one commit more, `migrate by coduck`, written for neither side, that turns its record
   into format 8; and the commits on `main` that make the projects and issues. When `main` or a review ref moved
   meanwhile, it plans and writes again.
5. It checks what it wrote: each review's ref holds the chain it was copied from and one commit more, which changes
   `review.json` alone, to the record planned, and each project and issue is on `main` as planned. When anything
   does not hold, it says what and `the state repository does not hold what the migration wrote into it as planned,
   so no review was removed from its clone`, and exits 1; no clone is touched.
6. It takes the reviews out of their clones: in each clone one transaction deletes each `refs/coduck/N` that it
   copied, while the ref still holds the commit it copied. A ref that moved since stays, and is named: `review tool/3
   changed in its clone after it was copied to tool3-fix-the-split; nothing of it was removed there`.

What it makes of a review:

- **Its name**: the letters of its repo's name followed by its number, and the words of the title its opening
  commit's record holds, as [How a review is named](#how-a-review-is-named) says.
- **Its record**: that of format 7 with `repo` and `project` taken out and `product`, `clone`, the clone it was kept
  in, `formerly` and, where a remote gave the product, `found` put in; its threads, edits, notes and run
  specifications stay as they were, and so does its opening commit, by which the reviewer's drafts and what the
  browser last showed of it are kept, so both stay.
- **Its product**: the one product whose origin is a remote of its clone, found as `coduck review new` finds one; else
  the product the map file gives for its project name; else the one the map gives for `*`.
- **The map file** that `-m FILE` names holds one line per key: a project name of format 7, or `*` for the reviews
  that no line and no remote of their clone give a product, a space, and a product, named in full, by its id or by
  its words. Any other line is refused with its number, as `products.map:3: a line of the map is a project name or
  *, a space, and a product: LINE`, and so is a map that cannot be read, before anything is written.
- **Its projects**: each project name the reviews carry becomes a project, or is the one project of the state
  repository whose words are that name, which gains the reviews in its `reviews`. A project made so is titled by the
  name as written, is of the product of its earliest opened review, open while one of its reviews is open and closed
  otherwise, and names its reviews in the order they were opened.
- **Issues of its branch**: the epic files, ending in `.epic.md`, that the branch of an open review adds, those at
  its head that its merge base does not hold, become issues, once, and so do the task files, ending in `.task.md`,
  that their lists name, whether or not the base holds those. An epic becomes one
  issue of the review's product: its title, its text, `todo` while one of its tasks is open or it has none and
  `complete` when all are closed, and as `children` the issues of its task items, in the order of its list; the
  project its header's `project` names, or else the review's, names it on its board. A task becomes one issue: its
  title, its text, its state, `blocked-by` naming the issues of the task files its `waits-for` names, its pull
  requests, and every other field of its header as written. Each issue is a commit of its own, written as whoever
  added its file first on the branch, at that time, and committed as `coduck`. A link of a text to the epic or to one
  of its task files becomes a link to the issue's file; another link stays as written and is said, as `issue NAME
  links to TARGET, which is not in the state repository`, and so is a `waits-for` that names no task of the epic.
  An epic file that stands on the base already is brought in by no review, nor is a task a branch adds to such an
  epic, and the run says so: `the epic file PATH of review REPO/N stands on its base already, so no review brings it
  in`. The files stay on the branch as files like any other.

It prints a line for each review it brings in and what it makes of it, a line for each project it makes or adds to,
and a summary:

```text
tool/3: review tool3-fix-the-split, product 1-the-tool
notes/1: review notes1-plan-the-split, product 2-notes
made issue 2-split-the-work from plan/split.epic.md of notes/1
made issue 3-measure-the-split from plan/tasks/measure.task.md of notes/1
made project 2-wait-work, open, naming reviews tool3-fix-the-split
made project 3-split-work, open, naming reviews notes1-plan-the-split
moved 2 reviews of 2 clones into the state repository; made 2 projects and 2 issues
brought 2 reviews to format 9 in the state repository
```

What it refuses it prints on standard error, each after `coduck:`, and it then exits 1. It can run twice: a review
whose opening commit opens a review of the state repository was copied before and is not copied again, so a second
run does what is left and no more, as `tool/3: review tool3-fix-the-split was copied before; removed it from its
clone` for a ref the first run left in its clone, and with nothing left it prints `every review of the clones is in
the state repository`, then `every review and every ref of comments of the state repository is in the format this
version reads`, and exits 0. A run stopped while it writes the state repository leaves it as it was, since
that write is one transaction; one stopped later is finished by the next run.

In a clone it leaves everything but the refs `refs/coduck/N` of the reviews it brought in: the branches, the other refs,
the configuration and the objects, those of the reviews among them, until git's own garbage collection takes them. A
migration commit is no news for a waiting caller and nothing new in the page, and a version a session had from before
the migration still counts for `coduck review wait -s`. `deploy/install.md` gives the upgrade to 1.0.0 step by step, and
how to undo it before the server of 1.0.0 starts.

## The step to format 9

After moving in, `coduck state migrate` brings every review of format 8 and every ref of comments of format 1 or 2
in the state repository to format 9 and format 3, the formats this version reads. Stop every server of the state
repository first, so that none writes while it runs. Its steps, in this order:

1. It reads which reviews are in format 8 and which refs of comments are in format 1 or 2. With none, it prints `every
   review and every ref of comments of the state repository is in the format this version reads`, writes none of
   them and goes on with the pins, step 6.
2. Where the state repository has a remote, it fetches the remote's branches, its reviews, its comments and its pins
   into `refs/incoming/` of the state repository, where the server's fetch keeps them too and which each run empties
   first. A fetch that fails is refused with git's words. The fetch names its refs on the command line, so it writes
   no setting, keeps no `FETCH_HEAD`, follows no tag and prunes nothing.

   It then takes in what the remote holds further than this state repository, as a turn of the server's sync does:
   `main`, a review, a ref of comments or the pins that the remote holds at a commit which comes after the one here,
   so that this machine wrote nothing to it that the remote lacks, is set to the remote's commit. A ref that is new
   at the remote it leaves for the server, which takes it in at its first turn. It pushes nothing, and it makes no
   write of this machine again on what the remote holds, which the server alone does. It prints what it took in one
   line, as `took main, 1 review and 83 refs of comments in from the remote of the state repository`, each part
   where one moved and the pins named last, and no line where it took nothing; then it reads again what is in an
   older format, and with nothing left it prints the line of step 1 and goes on with the pins. This is what a
   machine meets that upgrades after another machine of its remote did: the remote holds each ref of comments one
   commit further, in format 3 already, so nothing is left to change.

   It refuses, changing no review and no ref of comments, while the remote still holds one of the refs it would
   change at another commit than the state repository does, one line for each, in the words of how the two stand.
   Where this machine holds commits the remote never got: `refs/coduck/reviews/12-fix-the-parser here holds commits
   that the remote lacks; start the server of the version that wrote them, so that it pushes them, or mend it by
   hand, then run coduck state migrate again`. Where each holds commits the other lacks:
   `refs/coduck/reviews/12-fix-the-parser here and at the remote each hold commits that the other lacks; mend it by
   hand, then run coduck state migrate again`. Where the remote holds it further and it could not be taken in, as
   after a hand moved the ref back here: `refs/coduck/reviews/12-fix-the-parser at the remote holds commits that
   this state repository lacks, and they could not be taken in; mend it by hand, then run coduck state migrate
   again`. What it took in before it refused stays. A ref the remote lacks is changed all the same, and the next
   push brings it there; `main` and what is in the format of this version already are not compared. It then keeps,
   under `refs/fetched/`, the commit the remote holds of `main` and of each ref of those families.
3. On each of those refs it makes one commit, `migrate by coduck`, written for neither side, that changes the record
   alone. A review's record loses `clone`, which goes into this machine's registry of clones with the review's
   product; `found` keeps its URL alone; `refs/heads/B` as `base` becomes the local branch `B`, and
   `refs/remotes/R/B` becomes `B` with `baseRemote` the URL of R: `found`'s URL where R is the remote `found`
   named, else the URL, without credentials, of the remote R of the record's clone, where that clone is on this
   machine and has it; with neither, it becomes what follows the first folder after `refs/remotes/`, as a local
   branch. `head` and `mergeBase` are the span a finished review recorded, or for an open one the commits that the
   `Head` and `Merge-Base` trailers name of its newest commit whose two differ, read in the state repository and
   checked in no clone, or null where no commit names two. A ref of comments gets `comments.json` in format 3, and
   every log of a thread stays as it is: a message written before has no id, and is named by its place. Each
   commit is made of the state repository, its author and committer `coduck`, its dates its parent's and its action
   id made of its parent's id, so two copies of one state make the same commits; only where a review's base came
   from its clone's remote can two copies that both migrate before either pushed make two commits of it, and the
   second's push is then refused.
4. It writes them all in one git transaction, each ref on the condition that it still holds what step 1 read, and
   reads and writes again when one moved meanwhile.
5. It checks that every ref holds the commit made for it and that every review reads, and prints a line for each
   review whose remote's branch it read as a local branch, as `review 12-fix-the-parser: its base
   refs/remotes/upstream/main is read as the local branch main, since no remote of this machine names it; coduck
   review set base mends it`, then what it did, as `brought 2 reviews to format 9 and 1 ref of comments to format 3
   in the state repository`.
6. Last, unless it refused anything, it brings in the pins of a version before 1.5.0, which kept them in the file
   `pins.json` beside the state repository, while nothing but the migration wrote the pins: while the pins ref,
   `refs/coduck/pins/home`, is not there or every commit of it is one the migration made. Where the file can be
   read, it makes each pinned project, each pinned view and each star of it, in the file's order, as a pin or a
   star made now on the page, each a write of its own that the server's next push brings to the remote where there
   is one; one that is set already writes nothing, so a run after one that stopped goes on where it stopped, and a
   run after a whole one changes nothing. A name that is no project, issue or review is brought in as it stands.
   One that does not land is named in a line of its own with the reason, as `the pinned view Open work of PATH is
   not brought in: a view named Open work is pinned already`, and the rest go on. Then it prints what it wrote, as
   `brought 3 pinned projects, 2 pinned views and 4 stars of PATH into the state repository; the file is left as
   it was`, PATH the file's path. A file this version cannot read it names, as `the pins file PATH holds what this
   version cannot read, so no pin or star of it is brought into the state repository; it is left as it was`. As
   soon as a person pinned, unpinned, starred or renamed anything, here or on another instance, every later run
   reads no pins file and prints, where one is there, `the pins are in the state repository already, so the pins
   file PATH is left as it was and not read`, so an upgrade brings back nothing you unpinned or unstarred since;
   with no file it prints nothing of the pins. The file always stays as it was, and nothing else of this version
   reads it. A copy of the state that migrates on its own before it meets the remote has no pins ref yet, so it
   brings its file in, and the sync then adds its pins as another instance's.

Nothing of a history is rewritten: every thread's log, edit, note and run specification stays byte for byte as it
was, and so does every anchor that names a `commit`. Run again, it writes no review and no ref of comments. A run
stopped before its transaction leaves `main`, every review and every ref of comments as it was, but for what it
took in from the remote, and the next run does the rest again. The next server pushes the new commits at its start,
each a fast forward of what the remote holds.

## Where things are kept

- **In the state repository**, `state.git` in the state folder: each review, the ref
  `refs/coduck/branches/PRODUCT/BRANCH/@N` or, opened before 1.5.0, `refs/coduck/reviews/NAME`,
  whose commits hold the description, one log of events per thread, the pending edits, the notes and the run
  specifications, each commit with the name of whoever acted as its author and the branch head and merge base it
  covered; products, projects and issues, one Markdown file each on `main`; and the comments on each issue and each
  project that has them, in a ref of its own, `refs/coduck/comments/issues/NAME` or
  `refs/coduck/comments/projects/NAME`; and the pinned projects, the pinned views and the stars, in the ref
  `refs/coduck/pins/home`; see [How a review is stored](#how-a-review-is-stored), [Products, projects
  and issues](#products-projects-and-issues), [How comments are kept](#how-comments-are-kept) and the pins below. Its
  own configuration holds the URL of its remote, when it has one, and the settings, when they are set there.
- **In the clone**: the branch under review, its base and its commits, which the review reads; nothing of the review.
- **On its remote**, when it has one: a copy of `main`, of the reviews, of the comments refs and of the pins ref as
  the last push that went through sent them.
- **On the server's disk**, in the [state folder](#where-the-state-folder-is), by default `~/.local/state/coduck/`: the
  reviewer's drafts (`drafts/`), the key that running code needs (`key`), the folders of runs (`runs/`), each server's
  in a folder of its own with its lock beside it, which hold a run's folder while it goes, the [registry of
  clones](#the-registry-of-clones), `clones.json`, the log of actions, `actions.log`, which holds every write of this
  machine that the remote has not taken yet, and `write.lock`, the one lock that every write takes, of a review, of
  `main`, of the comments, of the drafts, of the registry and of the pins, `repos`, the list of registered repos of the
  versions before 1.0.0, which nothing writes now and only `coduck state migrate` reads, and `changed`, the signal of a
  change: one line of 16 hex digits drawn at random, written anew after every write that the server or a command makes
  to a review, to `main`, to the comments, to the drafts or to the pins, an open among them, so that the server, the
  pusher, `coduck review wait` and `coduck watch` read this one small file and ask git only when it moved, or after a
  few seconds, for a change made by hand. `coduck state migrate` and the first commit that makes the state repository
  move no signal and are found the same way. It holds nothing else, and a lost or broken one only slows them down to
  those few seconds. These are the files of the state repository `default`, which the state folder itself is; every
  other state repository that `coduck state join` brings to this machine has its own `state.git`, drafts, registry, log
  of actions, lock, letter and signal in `repositories/NAME/` there, while the key, the folders of runs, `repos` and
  `current`, the one line that names the current state repository, are the machine's, and so is `backups/`, where
  `backups/before-VERSION/` holds the backup of the current state repository that `coduck upgrade` took before it
  installed VERSION, as `coduck state backup` writes one, and which nothing reads, and `upgrade.lock`, which an
  upgrade holds for its whole run so that one runs at a time (see [Upgrading](#upgrading)). A `pins.json` that a version
  before 1.5.0 left there stays as it was, and nothing reads it but `coduck state migrate`, which brings its pins into
  the state repository while nothing but the migration wrote the pins, and reads it no more once a person changed them.
- **For the integration with herdr**, in `herdr/` of that folder, the machine's too and of no state repository:
  `marks.json`, `discussions/` and `owners.json`, which only `coduck herdr` reads and writes; see [herdr](#herdr).
- **The pins** are the reviewer's, and live in the state repository: the ref `refs/coduck/pins/home`, whose tree holds
  one file, `pins.json`. It holds `{"format": 1, "projects": [...]}`, the names of the pinned projects in the order
  they were pinned. While a view is pinned it is in format 2, `{"format": 2, "projects": [...], "views": [{"name",
  "page", "query"}, ...]}`, the views in the order they were pinned, no two of one name and no two of one page of one
  query. While a star is set it is in format 3, `{"format": 3, "projects": [...], "views": [...], "stars":
  {"issues": [...], "reviews": [...]}}`, the views maybe none, and the full names of the issues and the reviews
  starred, each once, in the order starred. It is written in the lowest format that holds what it holds: when the
  last star is taken away it is in format 2 again, or in format 1 when no view is pinned either. CoDuck reads all
  three formats; the schemas are `src/coduck/stored/pins/1/`, `src/coduck/stored/pins/2/` and
  `src/coduck/stored/pins/3/`. Each pin, unpin, pin of a view, rename and unpin of a view, star and removal of a star
  is an entry of the log of actions and one commit on the ref, whose subject names it, as `pin project NAME`,
  `rename view OLD to NEW` or `unstar issue NAME`; it moves no version of `main`, of a review or of a comments ref,
  and the sync pushes it, fetches it and takes it in as it does the other refs, so a pin made on one instance shows on
  every other. Pins made on two instances while apart all land, in the order they reach the remote: a pin or a star
  set on both, or an unpin of what the other took away already, changes nothing; a view pinned on both under one
  name, with another page or query, is held back on the second with the words "a view named NAME is pinned already",
  as is a rename of a view the other renamed or unpinned meanwhile, and `coduck held list` lists it, `coduck held
  retry ID` tries it again once the name is free and `coduck held drop ID` drops it; a view of the same page and query
  under another name changes nothing. A name that is no project stays until it is unpinned, and a star on a name that
  names no issue or review until its star is taken away. Pins this version cannot read, as pins of a newer version or a
  commit made by hand with a slip, are left as they are and stop nothing but the pins and the stars: the page shows
  every project and says why where the pinned projects would be, and pinning and starring refuse, in the words "the
  pins ref refs/coduck/pins/home holds what this version cannot read: upgrade CoDuck if a newer version wrote it, else
  mend it by hand", until the ref is mended; nothing overwrites it, and a pin made on another instance meanwhile is
  held back with those words. The backup bundles the ref, and a restore brings the pins back with it.
- **In the browser**: the comment mode, what the browser last showed of each review, the key, once the page asked
  for it, and for each review the authors whose code you said may run. The outputs of a run that are yours alone
  live in the page's memory and are gone when you reload it.
- **In the server's memory**: the runs of code blocks that go, and the last twenty that ended, until it stops, and
  how the last push to the remote went; a restart forgets them.

The server keeps no database or queue, and the one log, the log of actions, holds only what the remote has not taken
yet; it adds nothing to what a read shows. The page and `coduck review wait` read the review refs, and the server reads
the products, projects and issues from `main` of the state repository and their comments from its comments refs,
all of them in the state repository, so a restart or an upgrade loses nothing but the runs, those that were going
and what it kept of those that ended, and the outcome of the last push, which the next server learns again with its
first push.

## The server

One server shows the reviews, products, projects and issues of the state repository with their comments, reads the code
of each review in this machine's clone of it, and pushes the state repository to its remote. The server listens on
127.0.0.1 only, refuses a request whose `Host` header does not name localhost or 127.0.0.1 with its own port, and
refuses a write without the header `X-Coduck: 1`, so that a page of another site in the same browser cannot reach it.
For that reason a port forward from another machine must use the same port number on both ends. Besides git, it starts
programs only to run a code block that someone asked for in the page, with the key that `coduck server key` prints, and
to say what a block can run on: it asks uv, with the network off, which Pythons it has, and systemd once whether it can
make a scope of the user's own; neither runs anything of a review. CoDuck itself reaches the network only through git,
which the server runs to push the state repository to its remote and to fetch from it, and the server or `coduck state
remote set URL` to test a new remote (see [The remote of the state repository](#the-remote-of-the-state-repository)),
and through uv, which fetches what a run needs while it prepares; what a block's script does on the network, as a SQL
block's `INSTALL` of an extension, is the script's own; what git fetches into a partial clone when it is read is the
user's choice of clone (see [CoDuck](../README.md#coduck)). See [Running code blocks](#running-code-blocks). When the
server stops, it stops a push still going, with every process of it, as it stops the runs.

[deploy/install.md](../deploy/install.md) has the steps for running the
server as a user service, upgrading it, and setting the names.

## The HTTP API

The page reads and writes through a JSON API under `/api/`, behind the guard above: every request names this
server in its `Host` header, and every request but a GET carries `X-Coduck: 1`. A refused request is answered with
`{"error": REASON}` and 400 for a malformed request, 404 for what is not there, 409 for what CoDuck refuses and
413 for a body of more than 64 MiB. Every write of a review, of its drafts, of `main`, of the comments, of the pins,
the views and the stars, and every upload, answers `signal` beside what its route below names: the value the
signal of a change (see [Where things are kept](#where-things-are-kept)) holds once the write is made, as `GET
/api/state/watch` answers it. The routes of the remote and of runs do not.

The routes of reviews name a review by its name in full, NAME; `GET /api/names/reviews/TEXT` (below) turns a short
form into it. A name that is no review answers 404, a review this version cannot read 409, and a write that needs
the code of a review whose clone is missing 409, in the words of the command. Every write is made as the web user, on
the reviewer's side:

- `GET /api/reviews` answers `{"reviews": [ENTRY, ...]}`, an entry for every review ref, in the order git lists them. An
  entry holds `name`, `opening` (the version of the commit that opened the review, its action id, or that commit's id
  for a review opened before 1.5.0), `version`, `head` (the head shown, see [The head the review
  records](#the-head-the-review-records)), `title`, `branch`, `base`, `baseRef` (the full ref the base resolves to in
  this machine's clone, null where it resolves to none), `recorded` (`{"head", "mergeBase"}`, the recorded span),
  `relation` (`same`, `behind`, `ahead`, `diverged` or `none`: how the head shown stands to the recorded head, none
  where this machine lacks one of them), `state`, `author`, `product` (`{"name", "title"}`, `title` null where the
  product's file is gone), `labels`, `projects` (every project the review belongs to, by the order of names), `partOf`
  (`{"issues", "projects"}`, those whose files name it), `clone` (`{"path", "missing"}`), `formerly` on a review a
  migration brought in, `opened`, `finished`, `activity`, `openThreads`, `drafts`, `pendingEdits`, `status`, `new`,
  `newSince`, `noteCount` and `newestNote`; a ref this version cannot read is an entry `{"name", "refused"}`.
- `GET /api/version` answers `{"version"}`, sixteen hex digits that change with everything the listing is made of.
- `GET /api/reviews/NAME` answers the view of one review: `opening`, `review`, the record, `name`, `product`, `labels`,
  `projects`, `through` (`{"project", "issues"}` for each project it belongs to through its issues), `partOf`, `clone`,
  `formerly` where there is one, `offered` (the labels its product offers), `status`, `description`, `version`, `head`
  and `mergeBase` (the span shown), `baseRef`, `recorded` and `relation` (as in the listing), `branch` (`{"relation",
  "remote"}`: how the branch in this machine's clone, or where no clone has it the recorded head, stands to the clone's
  record of the remote branch the review names, `same`, `behind`, `ahead` or `diverged`, and that remote branch as the
  clone names it, as `origin/feature`, null where the clone has none; null where this machine has neither head),
  `refusals` (`{"approve", "done"}`, the words an approval and a done would be refused with as the view reads the
  review, each null where nothing refuses), `descriptionBlob` (the id git gives the description's text), `marks` (how
  many marks needs input the conversation holds), `reviewer`, `draftsDigest`, `commits`, `files`, `unchangedFiles`,
  `notes`, `specs`, `threads`, `edits`, `drafts`, `repository` and `baseRepository`. `repository` is the repository of
  the review's branch with where it was read, the first that holds of `{"source": "remote", "url"}` (the record's
  `remote.url`), `{"source": "origin", "url"}`, `{"source": "found", "url"}` (the record's `found.url`), and in this
  machine's clone `{"source": "upstream", "url"}`, the remote of the branch's upstream, `{"source": "clone-origin",
  "url"}`, its remote `origin`, and `{"source": "folder", "path"}`, the folder of a clone with neither; null where there
  is no clone and the record names none. A URL of the clone is given without its credentials, and the clone's
  configuration is read for it only where the record names none. `baseRepository` is the record's `baseRemote` where it
  is not one repository with the branch's, else null. Each entry of `files` carries `blobs`, `{"base", "head"}`: the id
  of the object git holds at the file's path in the merge base and in the head, null where that commit holds nothing
  there, and for a submodule the commit it names; an entry of `unchangedFiles` has none. `?seenVersion=` and
  `&seenHead=` name what the page last showed, for what is new since. `GET /api/reviews/NAME/version` answers
  `{"opening", "version", "head", "mergeBase", "drafts", "remote"}`, `remote` sixteen hex digits that change when a
  fetch moves the clone's record of the remote branch the review names, which changes what the page says of the branch
  and whether Approve and Done wait, and `GET /api/reviews/NAME/news` the counts of what is new since what was seen,
  `{"commits", "actions"}`.
- `GET /api/reviews/NAME/file?path=PATH`, with `&mergeBase=` and `&head=` for the state the page read, answers a
  file's diff, with `blobs` for a file the review changes, `GET /api/reviews/NAME/blob?path=PATH` a file of the head
  read only, and `GET
  /api/reviews/NAME/place` where a thread on the anchor of its query would sit.
- `GET /api/reviews/NAME/tree?path=FOLDER&head=SHA` answers one level of the tree of the head SHA, read in the
  clone, at the folder FOLDER, as `src/coduck`: `{"head", "path", "entries"}`, each entry `{"name", "path",
  "kind"}`, `kind` being `folder`, `file`, `link` or `submodule`, the folders first and then the rest, each by the
  code points of their names. Without `path` it answers the top, with `"path": ""`; without `head`, the review's head
  now, for a finished review the head it recorded. It reads the head named as it is and writes nothing. It refuses
  with 400 a query that names anything but `path` and `head`, each once, a head that is no full id or a path that is
  no path of a file; with 404 a review that is not there, a head left out while the branch is gone ("review NAME has
  no branch head to show the files of: its branch is gone"), and a path where the head holds no folder ("no such
  folder at the head: PATH"); and with 409 a clone that is missing, in the words of `coduck product register`.
- `GET /api/linked?url=ADDRESS`, ADDRESS the whole address of a file on github.com, encoded, answers what the view
  of a linked file shows (see [Links to files of other repositories](#links-to-files-of-other-repositories)): for a
  branch under open review in a clone that knows the repository, `{"review", "path"}`; for a file, `{"ref", "read",
  "commit", "clone", "remote", "path", "kind", "language", "text"}`, `read` the full ref read, null for a commit,
  `kind` `file` or `link`, a link's text its target and a binary file's null; and for a repository that no clone a
  review names knows, `{"known": false}`. It refuses with 400 a query other than one `url` and an address of another
  shape, without repeating it; and with 404, a sentence for each clone that knows the repository, a ref none holds
  ("the clone PATH holds no branch, tag or commit of remote origin that REF/PATH starts with; it may not have fetched
  it"), a HEAD the clone does not know, and a path that is no file at the ref ("docs/gone.md is no file at main
  (9f1c2e4) in the clone PATH: nothing is there", or "it is a folder" or "it is a submodule"); for a branch with an
  open review it answers the review without looking for the file, which the review's own view then reads. It fetches
  nothing,
  writes nothing, reads only clones that reviews name, and no answer holds a remote's URL.
- `POST /api/reviews/NAME/actions` with `{"mode", "kind", ...}` acts at once in the mode `direct`, with `"needsInput":
  true` on a message to mark it, or makes a draft in the mode `scratch`; `PUT` and `DELETE /api/reviews/NAME/drafts/ID`
  change a draft and drop it. A new thread on lines of the description names them by `"anchor": {"side": "new",
  "startLine", "endLine", "blob"}`, `blob` being the view's `descriptionBlob`, the text it was read on; one that names a
  `commit` there is refused with 400, as a page loaded before 1.5.0 sends it, in words that say to load the page again.
  An apply, `{"kind": "apply", "thread", "message"}`, names its message by the message's `id`, or by its place among the
  thread's messages, from 0, which is stored as the message's id where it has one. A describe, `{"kind": "describe",
  "text", "over"}`, names in `over` the text it started from; where the description is another text by then, the two are
  merged by lines, and where both changed the same lines it is refused with 409, `conflict`, the merged text with git's
  markers, and `value`, the description now. `POST /api/reviews/NAME/post` with `{"verdict", "summary", "needsInput",
  "showed"}` is Post all. With the verdict approve, `showed` holds what the page showed of the review, `{"description",
  "head", "base", "baseRemote", "marks"}`: the view's `descriptionBlob`, its recorded head, the record's base, with
  `baseRemote` for a remote's branch, and its `marks`. An approval without them is refused with 400 ("this page was
  loaded before this version of CoDuck and does not send what you saw; load the page again and approve again"), and one
  whose values the review no longer holds with 409 ("review NAME changed since you read it (its description, its
  recorded head, its base or a mark needs input): read it again and approve again"); a Post all whose drafted describe
  meets a conflict answers 409 as a describe does, with `draft`, the draft's id. `POST /api/reviews/NAME/done` with `{}`
  is Done; `POST /api/reviews/NAME/notes` with `{"text"}`, and `PUT` and `DELETE /api/reviews/NAME/notes/ID`, add,
  change and remove a note; `POST /api/reviews/NAME/base` with `{"base"}`, a short name or a full ref, changes the base
  and records it as `coduck review set base` does, answering `{"version", "base", "baseRemote"}`; `POST
  /api/reviews/NAME/head` with `{"over": {"head", "mergeBase", "base", "baseRemote"}}`, the recorded span and the base
  the page showed, `baseRemote` left out for a local branch, records the head of the branch in this machine's clone of
  the review, with its merge base, as the review's recorded head, and answers `{"version", "head", "mergeBase"}`; it is
  refused with 409 on a finished review ("review NAME is done: commits after a done belong to the branch's next round")
  and where the record holds another span or base by then ("the recorded head of review NAME moved meanwhile, on another
  machine: the code diverged; reconcile the branch and write again"), and writes nothing where the review records that
  head already.
- `PUT /api/reviews/NAME/product` with `{"value": PRODUCT}`, a product's name in full, gives the review that product
  and answers `{"version", "product"}`; a name that is no product answers 404. `POST /api/reviews/NAME/labels` with
  `{"add": [LABEL, ...]}`, `{"remove": [LABEL, ...]}` or both adds and takes out labels and answers `{"version",
  "labels"}`, the labels after it.

The routes `/api/reviews/REPO/N/...` of the versions before 1.0.0 answer 404 as any address of no review does.

These are the routes of run specifications and runs. The four routes about
runs, to start, list, read and stop them, also carry `X-Coduck-Key`, the key that `coduck server key` prints, and are
refused with 403 without it or with another, in words that say how to get it, also while runs are off; with the
key, while runs are off, they are refused with 409 and the reason. While the server has no key, as when it could
not make or read its key file, runs are off: a request about runs whose `X-Coduck-Key` is any 64 hex digits is
refused with 409 and that reason, and one without such a value with 403. The others need no key:

- `POST /api/reviews/NAME/specs` with `{"name", "python", "requirements"}` makes a run specification and answers
  `{"version", "spec"}`, the review's new version and the specification's id. `PUT /api/reviews/NAME/specs/ID`
  with the same three fields changes it, and `DELETE /api/reviews/NAME/specs/ID` removes it; both answer
  `{"version"}`, and a change to what the specification holds already writes nothing. The review's data
  (`GET /api/reviews/NAME`) has them as `specs`, in the order they were made, each with its `id`, the three
  fields, `author`, `role`, `at`, `seq` and, once changed, `changedBy`, `changedRole` and `changedAt`.
- `GET /api/reviews/NAME/runtimes` answers what the review's blocks can run on, found as
  [What a block runs on](#what-a-block-runs-on) says:
  - `off`: null while runs can go, else the reason they are off, such as a folder of runs that is a link or that
    other users can enter, or a key that others can read. Every request about runs is then refused with it.
  - `home`: the server's home folder, under which the page shows a path as `~/...`.
  - `worktree`: the folder of the worktree that has the branch checked out, or null, as while the clone is
    missing.
  - `uv`: whether `uv` is on the server's path.
  - `sql`: `installed`, each with `version` and `path`; `releases`, the versions uv can fetch from 1.5.0 on; and
    `builds`, each with `build`, the folder's name under `build/`, and `path`.
  - `python`: `venv`, null or `path`, `python` (its version, or null when its `pyvenv.cfg` does not say it),
    `duckdb` (the version of the duckdb it holds, or null) and `editable` (whether that duckdb is an editable
    install, whose import may build); `pythons`, the Python versions uv has, each with `version` and
    `implementation`, empty without uv; and `specs`, as in the review's data.

  It starts no program but uv, which it asks with the network off which Pythons it has.
- `POST /api/reviews/NAME/runs` asks for a run with `{"kind", "file", "parts", "on"}`, and answers at once with
  `{"run": ID}`:
  - `kind`: `sql` or `python`.
  - `file`: the file name of the blocks, or null for a block alone.
  - `parts`: the code of each part, in order: 1 to 100 texts without NUL, of at most 1,048,576 characters
    together.
  - `on`: what to run on, for SQL `{"source": "installed", "version": "2.0.1"}`,
    `{"source": "release", "version": "1.5.3"}` or `{"source": "build", "build": "release"}`, for Python
    `{"source": "venv"}` or `{"source": "spec", "spec": ID}`.

  It refuses with 404 a program, build, `.venv` or specification that is not there, and with 409 a release or a
  specification while `uv` is not on the path, a limit that its setting does not give, a third run, a run while the
  server stops, a run of a review whose clone is missing, and every run while runs are off.
- `GET /api/reviews/NAME/runs` answers the runs that go for the review, so that a page that did not start one,
  as after a reload or in another tab, can show it and stop it: `runs`, the oldest first, each with `id`, `kind`,
  `file`, `on` and `phase`; `going`, how many runs go on the server, for every review; `most`, how many it takes at
  once; and `limits`, as a run's view has them, or null while their settings are wrong.
- `GET /api/runs/ID` answers the run as it is now:
  - `id`, `review` (the review's name), `kind`, `file` and `on`: the run as it was asked for.
  - `phase`: `preparing`, `running` or `done`. While it prepares, `preparing` says `fetching` (through uv) or
    `building` (the `.venv`'s first import), else it is null; `prepareText` holds the last 64 KiB of what
    preparing printed, also once the run is done.
  - `stopping`: whether a stop was asked and the run has not ended; `seconds`: how long it has run, or ran, from
    the start of its script, null before.
  - `outcome`, once done: `finished`, when the script ended by itself, with any exit status; `stopped`, by Cancel or
    a limit, also while it prepared; `failed`, when it could not prepare, start or be watched, as when something
    wrote to the driver's own pipe, with the reason in `error`. A finished run whose measuring failed says so in
    `error` too.
  - `limits`: `seconds`, `memory` as its setting gives it, and `scope`, whether a scope holds them.
  - `configuration`: what the run measured, as the header fields below.
  - `parts`, one for each part, in order: `text`, what it printed so far; `dropped`, how many bytes the output limit
    dropped; `done`; `ran`, whether it started; `joined`, the number of the part whose text holds its output when
    the two could not be told apart, or null; and `header` once the run is done, else null.
- `DELETE /api/runs/ID` stops a run: its whole process group and its scope are asked to end, and are killed when
  the group has not ended five seconds later, thirty while the `.venv`'s import builds; the question after the
  script, of what the run ran on, then has five seconds. It answers as `GET` does, at once, and changes
  nothing of a run that ended. A run the server no longer keeps, past the last twenty that ended, answers 404.

A part's `header` holds the header fields of its output block, each only where it applies, for the page to write
the block from: `duckdb`, the version and source id, as `2.0.1 (8d78114e90)`; `python`, the interpreter's version;
`packages`, as `pandas 2.2.3, numpy 2.1.0`; `extensions`, as `httpfs v1.5.6, spatial`; `exit`, the exit status
when it is not 0, or `killed by SIGKILL` when a signal ended the program; and `stopped`, as `time limit 60 s`,
`memory limit 4 GB`, `disk limit 4 GB`, `cancelled at 8 s`, or why the part did not run: `not run, part 2 raised
ValueError`, `not run, part 2 does not compile`, `not run, the program ended in part 2`, `not run, the time limit
stopped part 2`, `not run, the memory limit stopped part 2`, `not run, the disk limit stopped part 2`, `not run,
cancelled in part 2` or `not run, cancelled while preparing`. A limit or a Cancel that came after the last part
ended says so in the last part's `stopped`. A program's exit status goes on the part during which it ended,
the last part when it ended after them all. Once the run is done, the `text` of a part that dropped output ends
with a line that says how many bytes, and the `text` of a part whose output could not be told apart is a line that
names the part whose text holds it; both lines are in square brackets.

The routes of products, projects and issues read and write the state repository with the checks of the command, in
its words, without what the command adds about its own options and verbs: where the command refuses with
`FILE opens with a header; give the fields with the options, and the title and text in FILE`, the server answers
`the text opens with a header`. A name in a path or in a body is a name in full; a short form, as an id alone, names
nothing. Every
answer holds `version`, the version of `main` after the request, the action id of its newest commit or that
commit's id where it carries none, null before the first change, and every
write is made as `coduck.webuser`, or else `user.name`, as git's configuration in the state repository gives it, on
the reviewer's side. A body with a key the route does not take or a value of another type, and a value the command
refuses, as a title, a label, an assignee, a state, an origin, a pull request, a twin, a text, or an issue with no
product, answer 400;
a name that leads nowhere 404; and a change of a thing that cannot be read, an item that is not in its list, a
list that holds an item a header cannot hold, a board that nests deeper than the server writes JSON, a state
repository CoDuck cannot read as a whole, also for `/api/state/version`, and a state repository whose configuration
names no web user, 409.

- `GET /api/state/version` answers `{"version"}`, cheap enough to ask again and again.
- `GET /api/state` answers `{"version", "name", "path", "format", "problems", "release"}`: the name of the state
  repository the server serves, the path of it, its format, 1, how many problems it holds, and the version of CoDuck
  the server runs, as `coduck version` prints it without the word, as `1.7.1`. A server before 1.7.1 gives no
  `release`.
- `GET /api/problems` answers `{"version", "problems"}`, each problem `{"path", "line", "words", "group", "kind",
  "name"}` in the order of `coduck state problems`: `line` is null where there is none, `group` is the kind of problem,
  as under [The commands of the state repository](#the-commands-of-the-state-repository), and `kind` and `name` are
  those of the thing it belongs to, null for a problem of the repository. A problem about one field also holds `field`,
  the field, and one about a name that leads nowhere or stands twice `ref`, the name as written. The views list a
  thing's problems in the same form.
- `GET /api/products`, `/api/projects` and `/api/issues` answer `{"version", "products"}`, `projects` or `issues`:
  the rows of every thing of the kind, open, closed and unreadable, in the order of the command's list.
- `GET /api/products/NAME`, `/api/projects/NAME` and `/api/issues/NAME` answer `{"version", "product"}`, `project`
  or `issue`: the view of one thing.
- `POST /api/products` with `{"title", "text", "origin", "labels"}`, `POST /api/projects` with
  `{"product", "title", "text", "labels"}`, and `POST /api/issues` with
  `{"title", "text", "product", "state", "labels", "projects", "parents"}` make a thing and answer `{"version",
  "name"}`, for an issue with its `state`. The title, and a project's product, are needed; the others may be left
  out. An issue takes the states and the product as `coduck issue new` does.
- `PUT /api/KIND/NAME/FIELD` with `{"value"}` sets the `title` or the `text`, the `origin` of a product, null taking
  it away, the `state` or the `product` of a project or an issue, and the `twin` or the `milestone` of an issue, null
  taking the twin away as `coduck issue unset` does and a milestone being one line that holds more than space, and
  answers `{"version", "value"}`, the `value` null for one taken away. Null takes away the origin and the twin alone:
  for every other value it answers 400. A change
  may also carry `"over"`, the value it was made over, as the view of the thing gave it; the server compares it with
  what the thing holds in the same write, and when the thing holds another value by then it writes nothing and
  answers 409, as "issue NAME has another state since it was read", with `value`, the value it holds. A `text` over
  another text than the thing holds is merged by lines with it, as git merges three texts, the one it was made over
  being the base: where the two changed other lines the merged text is written and is the `value` answered, and
  where they changed the same lines it writes nothing and answers 409, "issue NAME has another text since it was
  opened", with `value`, the text it holds, and `conflict`, the merged text with git's markers, the sides labelled
  `this instance` and `the remote`. A change to the value the thing holds already writes nothing, whatever `over`
  says, and a change without `over`, as the commands make, is made over whatever is there and records the value it
  replaced as what it was made over, which its entry in the log of actions is compared with on a replay. An `over`
  that is no text answers 400.
- `POST /api/KIND/NAME/FIELD` changes a list, the `labels` of any kind, the `issues` of a project, the `assignees`,
  `children`, `blocked-by` and `pull-requests` of an issue, and the `reviews` of a project or an issue, with
  `{"add": [ITEM, ...]}`, `{"remove": [ITEM, ...]}` or `{"move": ITEM}`; `"before": ITEM` places what `add` or `move`
  gives before an item of `issues`, `children` or `reviews`, and `move` is for those three alone. An item added to
  `reviews` is the name in full of a review of the state repository, and an assignee is text, as a label is. It may
  also carry `"over"`, the list it was made over, its items in their order,
  as the view gave it: when the change would change the list and the list holds another sequence by then, another order
  of the same items included, it writes nothing and answers 409, as "issue NAME has other labels since they were read",
  with `value`, the list it holds. It answers `{"version", "was", "items"}`: the list as the change found it, and the
  whole list after it.
- `POST /api/changes` with `{"changes": [CHANGE, ...]}`, 1 to 500 of them, makes them in their order, each on what
  the ones before it made, as one commit on `main`, and answers `{"version", "results"}`, one result for each change
  in the order of the request. The page sends it for an action on the rows checked, a move or a drop on a board,
  Accept all and Undo.
  - A change names its thing by `kind`, `issue`, `project` or `product`, and `name`, in full, and then holds what
    the route of its field takes: `{"kind", "name", "set": FIELD, "value", "over"}`, `over` optional, sets a value
    as `PUT /api/KIND/NAME/FIELD` does, and `{"kind", "name", "field": FIELD, "add": [ITEM, ...]}`, the same with
    `"remove": [ITEM, ...]` or `"move": ITEM`, with `before` and `over` where `POST /api/KIND/NAME/FIELD` takes
    them, changes a list. All the changes of one request have one action, `set`, `add`, `remove` or `move`.
  - A result is `{"value", "wrote"}` for a set and `{"was", "items", "wrote"}` for a change of a list. `wrote` says
    whether that change gave its thing's file other bytes than the changes before it left there, and `was` is the
    list as those changes left it, which `main` may never have held. `version` is the version of the new commit, or
    of the one `main` already pointed at when the files end as `main` holds them, as when no change wrote.
  - A change that finds its thing holding what it gives writes nothing, `"wrote": false`, whatever its `over` says:
    an add of items the list holds already, a set of the value it holds, a move to where the item stands. A set over
    another value than the thing holds and than the new one, a text among them where its merge by lines conflicts, a
    remove or a move of an item, or a `before`, that the list no longer holds, and a change of a list over another
    sequence than the list holds, where it would change the list, refuse the request.
  - One refusal refuses every change, and nothing is written. The checks come in this order: the body, the shape of
    each change, that they have one action, the name the server writes under, the values, and last each change on
    `main`. A refusal that one change causes carries `change`, its place counted from 0, `value` beside it where the
    change was made over another value or list than the thing holds, and the words of the single route after the
    kind and the name, as "issue 448-keep-the-anchor: issue 448-keep-the-anchor has another state since it was
    read". A body with another key than `changes`, no changes or more than 500 answers 400 "a change of many things
    takes changes, a list of 1 to 500 changes", and changes of more than one action 400 "a change of many things is
    one action".
  - The commit is written as the web user on the reviewer's side, as every write here, and changes exactly the files
    whose bytes then differ from `main`; its subject is the subjects of the changes that wrote, joined as [The state
    repository](#the-state-repository) says.

The routes of comments read and write the comments refs (see [How comments are kept](#how-comments-are-kept)), with
names in full, as the routes of things take them. Every write is one commit on the thing's comments ref, as
`coduck.webuser`, or else `user.name`, on the reviewer's side, and none moves `main`:

- `GET /api/issues/NAME/comments` and `GET /api/projects/NAME/comments` answer `{"version", "main", "path", "blob",
  "textLine", "twinned", "digest", "threads"}`: the newest commit of the ref, null before the first comment; the
  commit of `main` read; the path of the thing's file; the id git gives the text of that file there as a blob; the
  line of that file, counted from 1, where the text below the title starts, null when there is none; whether the
  thing has a twin at that `main`, which only an issue has; the digest that the watch answers as `comments`, at the
  time of the read, null while there is no comments ref at all, so that a page can tell an answer older than what
  the watch told; and each thread, in the order of the ids, as `{"id", "anchor", "position", "place", "outdated",
  "state", "mirrored", "waiting", "events"}`, with `quote` on a thread opened with one. On a thread on the whole
  thing `anchor`, `position` and `place` are null; `state` is `open` or `resolved`; `mirrored` is true on the
  mirrored thread of an issue; and `waiting` is true on an open thread whose last word, the one that came in last,
  is the agent side's. Each event has `type`, `author`, `role` and `at`, and `through`, `body`, `anchor`, `lines`,
  `quote` and `message` where they apply. A message also has `id`, its own or `#N` by its place for one written
  before format 3; `number`, its place among the messages of the thread's log, from 1, which its address on the
  page names; `body`, the text it has now; `comment`, the address of its comment, null while it holds none; and
  `versions`, its earlier texts, the oldest first. An edit also has `of`, `{"author", "at"}` of the message it
  names, and, where it replaced a text, `was`, that text. The messages of the mirrored thread stand in the order of
  their times, every other event at its place in the log. A thing whose file is not on `main` answers 404, as
  "there is no issue NAME".
- `POST` to the same path writes one action and answers `{"version"}`, the new version of the ref, and for a new
  thread also `thread`, its id: `{"kind": "thread", "body"}` on the whole thing, with
  `"anchor": {"startLine", "endLine", "blob"}` on lines of its file, `blob` being the `blob` the view gave, the id
  git gives the text of the file it was read in, and with an anchor perhaps `"quote"`, the words
  selected, one line of 1 to 300 characters, or without an anchor `"mirrored": true`, which starts the mirrored
  thread; `{"kind": "reply", "thread", "body"}`; `{"kind": "resolve", "thread"}`; `{"kind": "reopen", "thread"}`;
  and `{"kind": "mirror", "thread"}`, which marks a thread as the mirrored one. What a mirrored thread refuses, as
  [How comments are kept](#how-comments-are-kept) lists it, answers 409, a new thread on lines with `mirrored` 400,
  and so do the actions `receive` and `edit`, which no request writes. The anchor's `commit` is the full id of a
  commit of `main`, the `main` of the
  view the page shows, and its lines are read there. When `main` changed one of them since, the thread is refused
  with 400 as "a thread on lines 7 to 8 of issues/NAME.md at C would be outdated at once; its commit must be on main
  of the state repository, and its lines unchanged from there to main"; lines that only moved are taken, and the
  thread sits where they are now. Any other shape, a message of white space alone, a commit that is not on `main`
  and lines the file does not have answer 400; no such thing and no such thread 404; a comments ref that was
  replaced while the write was made, a write that clashed with others fifty times, and a state repository whose
  configuration names no web user, 409.
- `GET /api/comments` answers `{"digest", "issues", "projects"}`: the digest that the watch answers as `comments`,
  and for each issue and project whose file is on `main` and that has a thread, `{"open", "resolved", "waiting"}`,
  how many threads are open and resolved, and how many open ones wait on the reviewer.

A comments ref this version cannot read answers 409 on the first two, in the words of [How comments are
kept](#how-comments-are-kept), the refusal of a GET with `digest` beside `error`, and `GET /api/comments` leaves it
out.

The routes of [attached files](#attached-files) upload a file and serve one:

- `POST /api/FOLDER/NAME/assets?name=GIVEN`, FOLDER being `products`, `projects`, `issues` or `reviews` and NAME the
  thing's name in full, attaches the body, the file's bytes as they are with no form and no encoding, under the name
  made of GIVEN. Without `name`, or with an empty one, the file is `pasted`, with the suffix of its `Content-Type` where
  that is `image/png`, `image/jpeg`, `image/gif` or `image/webp`; the type is read for nothing else, and the bytes are
  never looked at for one. It writes as `coduck.webuser`, or else `user.name`, on the reviewer's side, and answers
  `{"version", "path", "link", "markdown", "name", "image", "wrote"}`: `main` after the write,
  `assets/issues/12-x/crash.png`, `/assets/issues/12-x/crash.png`, the line an `attach` of the command prints, the
  stored name, whether it is one of the four image types, and `wrote`, false when the folder held those bytes already
  and nothing was written.
- Its length is judged before its body is read: an upload without `Content-Length` answers 411, "an upload carries
  its length in Content-Length", and one whose length is above the limit 413, "a file attached holds at most
  5,242,880 bytes (5 MB), and this one holds 9,437,184", at once; a body of at most 64 MB is then taken off the
  connection in pieces, unread, and a longer one is not taken. An empty file answers 400, "the file is empty, so
  there is nothing to attach"; a query with another key than `name`, or `name` twice, 400; a name that names no
  thing 404, as "there is no issue 99-x", and another FOLDER 404, "nothing at POST ..."; `assets` or a folder on
  the way that is no folder, a state repository CoDuck cannot read and a `main` that kept moving 409. Without
  `X-Coduck: 1`, or with another Host, it answers 403, as every write.
- `GET /assets/FOLDER/NAME/FILE`, and `GET /assets/branches/...` with the path of a review's ref and the file,
  answers the plain file at exactly that path of `main` as it is now, each segment decoded, whatever its name, size
  or thing. A `.png`, `.jpg`, `.jpeg`, `.gif` or `.webp` file, in any case, comes as `image/png`,
  `image/jpeg`, `image/gif` or `image/webp`, which a browser shows; every other file, an SVG among them, comes as
  `application/octet-stream` with `Content-Disposition: attachment; filename*=UTF-8''NAME`, which a browser
  downloads. Every answer of it carries `X-Content-Type-Options: nosniff`, so that no browser guesses another type,
  `Content-Security-Policy: sandbox`, so that a file opened whole runs no script with the page's origin, and
  `Cross-Origin-Resource-Policy: same-origin`, so that the page of another site can neither show nor probe the files.
  It answers 404 "no file assets/issues/12-x/crash.png on main" where `main` holds no plain file at that path, a
  link, a submodule and a folder among them; 404 "nothing at GET /assets/..." for an address of another shape,
  where a segment is empty, `.` or `..`, or holds a slash or a control character once decoded, or the folder is
  none of the four; and 409 for a state repository CoDuck cannot read. It reads no other commit than `main`'s, no
  clone and no file outside `assets/`, and guesses no type.

The page reads these besides, and keeps the pins, the views and the stars with the routes under `/api/pins`:

- `GET /api/state/watch` answers `{"version", "comments", "reviews", "pins", "remote", "signal"}`: the version of
  `main`, sixteen hex digits that change with every write to a comments ref of the state repository, sixteen that change
  with every write to a review, the version of the pins ref, and sixteen that change with the remote's URL and the
  outcome of the last push, each null while there is none; for pins this version cannot read the pins' digest is
  `0000000000000000`; and the signal of a change as it read it, null while there is none. While the signal holds the
  value of its last answer, and neither the remote's setting nor the outcome of a push changed, it answers what it read
  from the refs again from memory, asking git nothing, for three seconds at most, so a ref moved by hand shows within
  three seconds. Every page asks it twice a second while it is in view and every three seconds while it is hidden, one
  request at a time, to know when to read again; a move of `remote` alone reads the remote again, and no view, and a
  move of `signal` alone reads the version of the review shown and the listing's again, and no view.
- `GET /api/remote` answers the server's view of the remote, `{"url", "last", "pending", "fetched", "waiting",
  "held", "log", "problems"}`: `url` as the configuration holds it now, or null; `last` null before the first push
  for that setting, or `{"at", "ok", "sent", "refused", "error", "seconds"}`, when the push ended, whether every ref
  reached the remote, how many refs it sent that the remote lacked, each ref the remote refused as `[REF, WORDS]`
  with git's words, git's words for a push that failed as a whole, or null, and how many seconds it took;
  `pending`, true while a push goes or is about to start; `fetched` null before the first fetch for that setting,
  or `{"at", "ok", "error", "seconds"}`, when the last fetch ended, whether it reached the remote, git's words where
  it did not, and how many seconds it took; `waiting`, how many writes of this machine the remote has not taken
  yet; `held`, how many are held back; `log`, `{"entries", "bytes"}`, the entries the log of actions holds and its
  size; and `problems`, each ref the sync can neither take in nor build again as `{"ref", "words"}`. Without a
  remote `url`, `last` and `fetched` are null, `pending` is false and `problems` empty, and a read makes no state
  repository.
- `PUT /api/remote` with `{"url": URL}` and nothing else sets the remote as `coduck state remote set URL` does, its test
  included: it answers 400 for white space or a control character, 409 for the origin of a product and for a test
  that failed, `{"error": "the remote was not set: WORDS"}`, and otherwise the view, whose
  `last` is the test. A push in flight for the setting before is stopped. `DELETE /api/remote` takes the remote away,
  also when there is none, and answers the view without a remote.
- `POST /api/remote/push` with `{}`, Try again, pushes now and answers the view at once; the outcome follows
  through the watch. Without a remote it answers 409.
- `GET /api/feed` answers `{"version", "inbox", "problems", "open", "latest", "pins", "pinsProblem"}`: how many
  issues the inbox holds, how many problems there are, how many issues are open outside the inbox (proposed, todo, in
  progress and paused), the rows of the ten of them with the newest `activity`, newest first, those with none last,
  then by name, for each pinned name `{"name", "project"}`, with the project's row, or null for a name that is no
  project, and `pinsProblem`, null, or the words of the refusal below when the pins cannot be read, with
  `pins` empty then. An issue that cannot be read has no state, so it is not open.
- `GET /api/search?q=WORDS` answers `{"version", "issues", "projects", "products"}`, the rows of the things whose
  name and title, joined by a space, hold every word of WORDS, ignoring case: at most six issues and four projects,
  the open ones first, then the newest made first, then by name, and at most three products, by name. A thing that
  cannot be read is left out. The query is one `q` and nothing else, of at most 200 characters, more than space and
  without NUL; any other query answers 400.
- `GET /api/names/KIND/TEXT`, KIND being `products`, `projects`, `issues` or `reviews`, answers `{"name"}`, the
  full name that TEXT names as the command reads a name (see [The commands of the state
  repository](#the-commands-of-the-state-repository) and [How a review is named](#how-a-review-is-named)), the one
  route that takes a short form. Where nothing fits it
  answers 404 with the command's words, and with `hint`, the one name the text may mean, where there is one; where
  an id or words fit several, 409 with `names`, the names that fit.
- `GET /api/loops` answers `{"version", "loops", "more"}`: each loop of `children` and then of `blocked-by` among the
  issues CoDuck can read, once, as `{"field", "names"}`, the names along the field starting at the least of them;
  at most 100 loops, and `more` true when there are others.
- `GET /api/pins` answers `{"pins"}`, the names pinned, in the order they were pinned.
- `PUT /api/pins/NAME` with `{}` pins the project NAME at the end, unless it is pinned already, and answers
  `{"pins", "version"}`, `version` that of the pins ref once the write is made; a name that is no project answers
  404, and a body other than `{}` 400.
- `DELETE /api/pins/NAME` takes NAME out of the pins and answers `{"pins", "version"}`; a name that is not pinned
  answers 404.
- `GET /api/pins/views` answers `{"views"}`, the views pinned of Issues and of the Reviews list, each `{"name",
  "page", "query"}`, in the order they were pinned: `page` is `issues` or `reviews`, and the query what follows the
  `?` of the view's address on that page.
- `POST /api/pins/views` with `{"name", "page", "query"}` pins a view at the end, `PUT /api/pins/views/NAME` with
  `{"name"}` renames the view NAME in its place, and `DELETE /api/pins/views/NAME` unpins it; each answers `{"views",
  "version"}`. NAME is one part of the address, its slashes encoded. A name is one line of 1 to 80 characters, neither
  `.` nor `..`, which a browser drops from an address, kept without the white space at its ends, a page `issues` or
  `reviews`, and a query one line of at most 2000 characters without `#`, kept as it is; others answer 400, and so does
  a body with another field. A name that another view has, of either page, answers 409, "a view named NAME is pinned
  already", and so does a query that another view of the same page has, "this view is pinned already, as NAME"; the same
  view pinned again, of its name, page and query, and a rename to the name it has change nothing; a view that is not
  pinned answers 404. A pin of a project keeps the views and the stars, and a pin of a view keeps the projects and the
  stars.
- `GET /api/pins/stars` answers `{"stars": {"issues", "reviews"}}`, the full names of the issues and of the reviews
  starred, each in the order starred; two empty lists before the first star.
- `PUT /api/pins/stars/issues/NAME` and `PUT /api/pins/stars/reviews/NAME` with `{}` star the issue or the review NAME
  at the end, unless it is starred already, and `DELETE` on the same address takes the star away; each answers
  `{"stars", "version"}`, and keeps the projects and the views. A PUT takes a name in full: an issue whose file is on
  `main`, readable or not, and a review this version reads; another answers 404, "there is no issue NAME" or "there is
  no review NAME". A PUT with a body other than `{}` answers 400, "a star takes nothing but the kind and the name of
  what it marks, in its address"; a DELETE reads no body, as every DELETE of the pins does, and answers 404 for a star
  that is not set, "issue NAME is not starred". A star on a name that no longer names a thing stays until its DELETE.
  Any other kind than `issues` and `reviews` answers 404, as an address of nothing does.

Pins this version cannot read, a pins ref whose tree holds anything but `pins.json` in a format it reads, answer 409
on every route of pins, of views and of stars, in the words "the pins ref refs/coduck/pins/home holds what this
version cannot read: upgrade CoDuck if a newer version wrote it, else mend it by hand"; `GET /api/feed` and the watch
answer all the same, as above. A pin or a star is one commit on the pins ref, an entry of the log of actions, and
changes no version of `main`, of a review or of a comments ref; one that changes nothing writes nothing and answers
the version the pins ref has.

A change to what a thing holds already writes nothing and answers the version that is there. The rows and views:

- **An issue's row** holds `name`, `path`, `title`, `product` (`{"name", "title"}`, `title` null where the name
  leads nowhere, or null where the issue names none), `state`, `open`, `blocked`, `blockers` (how many open issues
  its `blocked-by` names), `labels`, `childCount`, `openChildren` (how many of its children are open), `partOf`
  (`{"projects", "issues"}`, the names of the holders that name it), `projects` (the names of the projects whose
  board holds it, directly or through the issues it is a part of, a part of a part among them, in the order of
  names; none for an issue in no project), `created` and `changed` (each `{"at", "by", "role"}`, `role` the side the
  commit recorded, `agent` or `reviewer`, or null for a commit that records none, as one made by hand), `activity`
  (its latest activity, the newest of `changed`, of the newest commit on its comments ref, a comment, a reply, a
  resolve or a reopen by either side, and of the newest commit that attached a file to it, by that commit's author
  time, author and side; null with none of them),
  `unreadable` and `problems`, a count. Of an issue that cannot be read none of its own fields is read: `state` and
  `product` are null, `open` and `blocked` false, `labels` empty, and `blockers`, `childCount` and `openChildren` 0.
  What other files and the history say of it stays: `partOf` and `projects`, from the projects and issues that name
  it, `created`, `changed` and `activity`, and `problems`, which counts what is wrong with it.
- **Its view** adds `fields` (each `{"key", "line"}` with `value` or `items`, every field as written), `text`, `raw`
  (the file), `board` (the rows of its children), `blockedBy` (each `{"name", "title", "state", "open", "missing",
  "unreadable"}`), `blocks` (names), `pullRequests`, `reviews` (each `{"name", "here"}`, with `title`, `state` and
  `product` where `here` is true, the name being a review of the state repository that this version reads), `partOf`
  with `{"name", "title", "state"}` for each holder, `problems` (the list) and `offered`, the labels its product
  offers. Where the issue holds them, it also adds `twin` and `milestone`, each its value, and `assignees`, its
  items; the view of an issue that holds none of the three has none of these keys, so that it is what a version
  before 1.8.0 answered.
- **A project's row** holds `name`, `path`, `title`, `product`, `state`, `labels`, `counts` (how many distinct issues of
  its board are in each of the seven states, `unreadable` and `missing`), `issueCount`, `blocked` (how many distinct
  open issues of its board are blocked), `created`, `changed`, `active` (the newest change of the project or of an issue
  on its board), `activity` (the newest of `active` and of the newest comments and attaches of the project and of the
  issues on its board), `unreadable` and `problems`. **Its view** adds `fields`, `text` (the brief), `raw`, `board`
  (null for one that cannot be read), `reviews`, as an issue's, `reviewsThrough` (each a review as in `reviews` with
  `issues`: a review that issues of its board name, children included, with those issues, in the order of the board,
  leaving out the reviews the project names itself), `problems` and `offered`.
- **A row of a board** holds `name`, `title`, `state`, `open`, `blocked`, `labels`, `product`, `missing`,
  `unreadable`, `loop`, `repeat` and `children`, its own rows; one that is missing, unreadable, a loop or a repeat
  has none.
- **A product's row** holds `name`, `path`, `title`, `origin`, `labels`, `issues` and `projects` (each
  `{"open", "closed"}`), `created`, `changed`, `unreadable` and `problems`. **Its view** adds `fields`, `text`,
  `raw`, `labelsInUse` (each `{"label", "issues", "projects", "offered"}`) and `problems`.

Every `product` of a row or a view has the form of an issue's, and every `created`, `changed`, `active` and
`activity` is `{"at", "by", "role"}`, as on an issue's row. `activity` is read for each request from the comments
refs, a ref this version cannot read counting by its newest commit too, and from the commits on `main` that attached
files; a comment moves no version of `main`, and neither a comment nor an attach moves `changed` or `active`.

## Backup and restore

Everything CoDuck keeps in git is in the state repository: the reviews, the products, projects and issues, the comments
and the attached files. Its remote is one copy (see [The remote of the state
repository](#the-remote-of-the-state-repository)), and a backup is another: `deploy/backup.sh FOLDER`, a script that a
timer can run, backs up every state repository of the machine, whichever is current, each by `coduck state backup DIR
NAME`: `default`, the one the state folder itself holds, into `FOLDER/state/`, and each other one, NAME, as a join made
it, into `FOLDER/state/repositories/NAME/`, as the state folder holds them. Each folder gets `state.bundle`, one git
bundle of `main`, of every ref under `refs/coduck/`, the pins ref among them, and of the copies under `refs/fetched/` of
what the remote holds, and beside it the log of actions, the reviewer's drafts, the registry of clones, the letter of
this instance and the remote's URL, all of one moment, since `coduck state backup` holds the lock every write to that
state repository takes while it runs; a file the state repository lacks is taken out of its folder, so that nothing of
an earlier backup stays there. The script then says what each bundle holds, as `wrote main of the state repository, its
12 reviews and its 2 refs of comments to PATH`, or `wrote main of the state repository team to PATH` for another one. It
bundles no clone, since a clone holds no review, and it takes nothing else of the state folder: not the key and not
`current`. Written while the remote cannot be reached, a write is in the log of actions until the remote takes it, so a
backup of the log keeps it too. [deploy/install.md](../deploy/install.md)
describes the script and its timer, and how to restore a state repository from its bundle or from the remote, with its
reviews. `coduck upgrade` takes a backup of its own before it installs a new version, into `backups/before-VERSION/`
of the state folder, from which the same restore brings the state repository back (see [Upgrading](#upgrading)).

The restore of `deploy/install.md` makes a new state repository in an empty place, `default` or a named one, fetches
every ref into it, so that the pins and the stars come back with the pins ref, and puts its files back beside it, the
letter among them, so that a joined instance makes ids of its own letter again; a backup made before 1.5.0 holds the
pins in `pins.json` beside its bundle, which the restore puts back and `coduck state migrate` then brings in as pins.
Restore a state repository's backup on the one machine whose disk it replaces, since two instances that hold one letter
make the same ids. A fetch without `+` moves a ref that is there already only forward, and refuses one whose commits
have parted from the bundle's, so a bundle made later than the restored copy can be fetched in on top of it. A state
repository this machine joined comes back from its remote by `coduck state join` again, which takes a new letter. A
bundle that a version before 1.0.0 wrote of a clone's review refs, `refs/coduck/N`, is fetched back into that clone, and
`coduck state migrate` then brings its reviews in.
