# Naming rules for Eagle items

## Format

Lowercase ASCII letters, digits and hyphens. 3 to 8 words. No spaces, underscores, parentheses, quotes, emoji, or numeric suffixes like `-2`.

Order: main subject, then the features that tell it apart from similar images (pose, expression, framing, medium, notable composition). The type and the dominant colour are already tags, so they only go in the name when they are the point of the picture.

```
luffy-grinning-holding-hat-brim-orange
bird-on-wire-until-death-text
art-of-the-thirteenth-essence-book-cover
```

## What goes in

- The subject: `luffy`, `teahouse`, `crab-legs`.
- A distinguishing feature: `grinning`, `red-lanterns`, `sunset`.
- Text that is clearly readable in the image: `veni-vidi-vici`, `fall-of-icarus`, `artist-in-studio`.
- Medium when it is not obvious: `-illustration`, `-manga`, `-poster`, `-watercolor`.

## What stays out

- Generic filler: `image`, `picture`, `design`, `nice`, `beautiful`, `aesthetic`.
- Type or colour that the tags already carry.
- Interpretation, mood, or the reason it was saved. That goes in the annotation.
- Guessed brands, artists, models, or unreadable text.

## Why this format

- Google and most DAM guides: lowercase, ASCII, hyphens over underscores and spaces. Underscores are not read as word separators by search engines.
- Eagle's own search treats a hyphen as a word break: a name `bird-on-wire-minimal` is found by `bird wire`, `bird-on-wire`, and `wire` (verified with `item_query` on 2026-12-05).
- Names survive export as file names: no `%20`, no case-sensitivity surprises on Linux.

## Sources

- Naming order and "keep it short": https://brandportal.to/blog/brand-asset-naming-conventions
- Descriptive titles, literal content, keep the old title as an alternative title: https://docs.wellcomecollection.org/visual-and-material-culture-cataloguing/metadata-framework/metadata-elements/title-brief-description
- Name, description, folder and tag each do a different job: https://cn.eagle.cool/blog/post/how-were-rethinking-image-organization-in-the-age-of-ai
- Lowercase, hyphens, no special characters: https://developers.google.com/style/filenames

## Process

1. Only rename items whose current name carries no information (`Pin on ...`, `(20) Pinterest`, `Home`, `Art`, `Search Results Page`).
2. Look at each image and write the name. The old name goes into the annotation as `Previous name: ...` so nothing is lost; `rename.py undo` restores both.
3. Check for uniqueness inside the batch and against the names already in the library.
