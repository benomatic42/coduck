# Finding things

The page has many addresses, one for each list and each thing, and every one of them has the same bar at its top.
This page shows how you find your way: the top bar and its four tabs, Home with what you pinned, the stars, the
search, the lists and their filters, the inbox, the way back, and the keys. The reference's
[The page](reference.md#the-page) says exactly what each control does.

## The top bar

![The top bar: the mark CoDuck, the tabs Reviews with the count 3, Projects, Issues and Products, then the search
field, the inbox icon with the count 4 and the cog.](pictures/top-bar.png)

From the left:

- **The mark**, CoDuck, goes to Home.
- **The tabs** Reviews, Projects, Issues and Products go to the four lists. The tab of the page shown is marked, also
  on a thing's own page: Reviews on a review, Issues on an issue.
- **The count on Reviews**, a red number, counts the reviews that are new for you, below.
- **The search** finds issues, projects, reviews and products by the words of their titles and names.
- **The inbox icon** opens the inbox, and counts the issues waiting there.
- **The cog** opens the settings menu: the remote of CoDuck's repository, the actions held back, the problems
  CoDuck found in its files, and the keyboard shortcuts. A number on it counts what needs your attention there.

The counts follow every change, also one an agent made, within a second, without a reload.

## The Reviews list and New for you

A review is new for you when something happened in it since you last wrote in it: you have not reviewed it yet, the
agent answered, pushed commits, changed the description or the base, or said the review is ready, or you have drafts
on it. The count on the tab Reviews counts those reviews, of every product, and a click on the count opens the
Reviews list at New for you; the word Reviews opens it at Open.

![The Reviews list at the pinned view Waiting on me, New for you with 3 reviews: the facets Product, Project and Labels
at the left; the bar with New for you, Open, Done, All and Pinned; under Starred, Fold accents in search, marked New
messages; under Everything else a Ready review marked Said ready and one marked Not reviewed
yet.](pictures/reviews-new-for-you.png)

Each row says why the review is new for you, with how long it has waited, as "New messages, 2m", and its state,
Needs input, Approved or Ready. Reading writes nothing, so the mark stays until you write in the review: a comment,
a reply, a resolve, an edit or a verdict takes it away, while a note and a change of the product or of the labels do
not. New for you is the first of the list's states, before Open, Done and All.

## Home

Home, behind the mark, holds what you keep close, in three sections: Pinned projects, Reviews and Issues.

![Home: under Pinned projects the card of Offline mode, with the bar of its board, 1 blocked, 1 open review, its five
open issues and its one open review; under Reviews the pinned view Waiting on me, with its pin, its pencil and three
reviews new for you; under Issues the pinned view Search with one issue.](pictures/home.png)

- **Pinned projects** holds a card for each project you pinned: the bar of its board by state, how many issues are
  blocked, and side by side its open issues and its open reviews.
- **Reviews** and **Issues** hold a list for each view you pinned of the Reviews list and of Issues, then the open
  reviews or issues that no card and no view above holds, under Other open reviews and Other open issues.

Each list shows its starred rows first, five at a time, with Show 5 more where it holds more. A click on a section's
heading folds it. With nothing pinned, Home is the two lists of what is open.

## Pinning a project and a view

**A project** is pinned with the pin on its row of Projects, or Pin on its page. It then has a card on Home and a
tile at the top of Projects. A second click takes the pin away.

**A view** is a list as you narrowed it: its words, its state, its facets and its sort, as the address holds them.
On Issues and on the Reviews list, Pin this view, at the right end of the bar, pins the filters shown under a name
you give, as "Waiting on me" for the Reviews list at New for you. The view gets a list of its own on Home, and while
the list shows those filters again the control reads Pinned.

## Renaming and unpinning a view

On Home, the head of a view's list starts with its pin, pressed: a click unpins the view at once, and the message
offers Undo. The pencil after the name, "Rename the view", opens a dialog with the name to change. A list shown at a
pinned view names it in its head, as "the pinned view Waiting on me", with the same pencil, and Pinned in its bar
unpins it. Pins and views are kept in CoDuck's repository, so every browser and every machine that shares it shows
the same ones.

## Stars

A star is your own mark on one issue or one review: the star at the front of its row, on Issues, the Reviews list and
Home, and Star or Starred after the title on its own page. A click sets it or takes it away, and so does `s` on the
row under the cursor. A starred thing stands first, in the section Starred of its list, while the filters keep it,
also once it is closed or done.

## The search

Typing in the search of the top bar opens a list of what has every word typed, in its title or its name: issues,
projects, reviews, found by their branch too, and products. The arrows move in the list, Enter opens the line
marked, and Escape closes it.

## The lists and their filters

Issues and the Reviews list work alike:

- **The search field** above the rows keeps those whose title or name holds every word; on the Reviews list also
  the author, the branch, the product and the project.
- **The states**: Open, Closed and All on Issues; New for you, Open, Done and All on the Reviews list, each with its
  count.
- **The facets** Product, Project and Labels, in a panel at the left: each value with how many rows it keeps, a click
  to choose it and a second to drop it. Project also keeps the rows that no project holds.
- **Two sections**, Starred and Everything else, each with its pages, as "1 to 25 of 41".
- **Labels on a row** are links: a click adds that label to the filters.

The filters live in the address, as `/issues?label=search`, so a reload, Back and a link keep them. Issues also has
Sort, by latest activity or by when an issue was made, and its rows can be checked, for a state, labels or a project
given to all of them in one change. Projects lists the projects, with Open and Closed, Product, Labels and Sort.

## The inbox

The inbox, the icon of the top bar, holds every issue nobody has triaged yet, of every product, with facets of its
own and the issue shown beside the list. [An issue](issue.md#the-inbox-and-triage) shows how to triage it.

## The way back

On the page of an issue and of a review, a line under the top bar leads back to the list that opened it, as
"Issues: starred" or "Offline mode: board", with "3 of 12" and arrows to the previous and the next row of that list.
So you go through the issues of a board or the reviews new for you one after the other, and back to the list at the
row you left. Reached by the search or a link, a thing shows its own place instead: an issue its project's board, a
review the issue or the project that names it.

## The keys

`?`, anywhere but in a field, opens the dialog Keyboard shortcuts, with the keys of the page shown first. On the
lists, `j` and `k` move the cursor over the rows, `Enter` opens the row under it, `s` sets its star, `/` goes to the
search field, and on Issues `x` checks a row and `n` opens New issue. Escape closes what is open, one at a time.

`Alt+/` (`Option+/` on a Mac) or `Ctrl+Q`, anywhere, a field too, opens the palette of commands, as the Tool finder
of Google Docs: every command of the page shown, then those of every page, each with its key where it has one. Type
a part of a name to narrow it, as `z` finds Zoom or `proj` Go to Projects, then press Enter, or click a command. It
holds the keys of the page, the pages of the top bar, the search, the settings and some controls, as Post all and
Done on a review or the star of an issue. Firefox on Linux keeps `Ctrl+Q` to quit; `Alt+/` works there.
