# A product

A product stands for one piece of software, as [Concepts](concepts.md#product) says: the application Lantern, or
Lantern sync, the service that carries its notes between devices. In the page a product has a card on the tab
Products and a page of its own. Both show what there is of the product, its inbox, its projects, its issues and its
reviews, each as a count that opens the list. This page shows what you do there; the reference's
[Products](reference.md#products) says exactly what each control does.

## The tab Products

Products, the fourth tab of the top bar, holds a card for each product: its title and id, its origin as a link, how
many labels it offers, and four counts. Each count is a link to a list narrowed to the product, a count of 0 too:

- **in the inbox**, the issues of the product nobody has triaged yet;
- **open projects**;
- **in no project**, its open issues that no board holds and that are not in the inbox;
- **open reviews**, which opens the Reviews list at that product.

![The tab Products with two cards, Lantern and Lantern sync. Each card shows the product's origin, how many labels it
offers, and four counts: in the inbox, open projects, in no project and open reviews.](pictures/products-tab.png)

Add a product, at the right of the head, makes one: its title, the name it will get, and its origin. It warns when
another product has that origin already, and makes the product all the same. An agent makes one with the command:

```sh
coduck product new -t "Lantern" -o https://example.test/lantern/lantern
```

```
created product 1-lantern
```

## The page of a product

A click on a card's title opens the product's page, as `/products/1-lantern`.

![The page of the product Lantern: its title, its origin with Change, four tiles Inbox, Projects, Issues and Reviews
with their counts, its text with Edit, and the labels it offers, defect, search and offline, each with how many
issues and projects carry it.](pictures/product-page.png)

From the top:

- **The title**, with its id and a pencil that edits it in place, and under it the name and who made and last
  changed the product.
- **The origin**, the address of the repository that holds the code, a link when it is a web address.
- **Four tiles**, Inbox, Projects, Issues and Reviews, the same counts as the card, and under them how many of its
  issues are open, of all of them. Issues counts the open issues in no project and not in the inbox, and opens Issues at those; Reviews
  counts the open reviews, "open, of 3", and opens the Reviews list at the product.
- **The text**, what the product is, in Markdown, with Edit and Zoom, which lays it over the whole window. It takes
  what every text takes, as [Writing](writing.md) shows.
- **The labels it offers**, below.

A product has no state and no comments, and its page has no keys of its own.

## Its origin

The origin is how a review finds its product. A review is opened in a clone of the code, and its product is the one
whose origin is a remote of that clone, so an agent never names the product when it opens a review. Change, beside
the origin, edits it or takes it away with Remove the origin; a product with no origin has Set the origin instead.

A clone whose remotes do not hold the origin, as a fork or a clone made from a path, needs telling once, with the
product named:

```sh
coduck product register lantern
```

```
clone /tmp/ada/src/lantern-copy/.git is a clone of product 1-lantern on this machine
```

It writes nothing into the clone: CoDuck keeps on this machine which clones belong to which product.

## The labels it offers

A label is any word, on an issue, a project or a review, and it belongs to no product. A product offers the labels
its things use most, so that Add label offers those first and the same word is written the same way each time.

The section Labels it offers lists them, each with how many of the product's issues and projects carry it and a
cross that stops offering it, and Offer label adds one. Under them, **In use, not offered** lists the labels its
issues and projects carry that it does not offer, each with "offer". A label written with a slip stands out there,
as `serach` beside `search`. On a row of Issues and of the Reviews list, a label the product does not offer is drawn
dashed.

The command offers labels in the same way, and `coduck product show` counts them:

```sh
coduck product add lantern labels defect search offline
coduck product show lantern
```

```
labels of product 1-lantern: defect, search, offline
product 1-lantern: Lantern
origin: https://example.test/lantern/lantern
labels offered: defect, search, offline
labels in use: defect (3 issues), search (1 issue), offline (1 issue, 1 project)
issues: 10 open, 0 closed
projects: 1 open, 0 closed
```

After these lines `product show` prints who made and last changed the product, its text and its version, left out
here.
