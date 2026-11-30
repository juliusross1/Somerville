# Somerville

## About

![Somerville mathematics font sample](images/somervillesample.png)

Somerville is an experimental variable mathematics font based on [Playfair](xxx.forthehearts.net).

**Note that Somerville is not ready to be usable as a math font for actual documents because...**  
- The font is very incomplete; in particular there are very few greek letters
- There are lots and lots of things that have not been done, and other bugs

This is an experiment with a variable math font.  Variable math is not an opentype specification (but [hopefully may be one day](https://github.com/harfbuzz/boring-expansion-spec/issues/136)).

The goal here was to explore.  In addition to this experimental font we have
- Notes on how this font was made [CREATION.md](CREATION.md)
- Some AI-created Glyphs scripts that were used to make this font, and could be used in the future

The idea behind the above is that many mathematical glyphs can be created automatically (or semiautomatically) from a small number of core component glyphs, which makes organizing and maintaining easier and could be used to assit creation of math companion fonts in the future.

## Features
There are some features in Somerville that are not present in most math fonts:
- It is a variable font with 3 axes; weight, width, optical size
- Like many math fonts, Somerville has size variants for integrals and brackets.  But Somerville also has many size variants for big operators such as summation, product, radical, coproduct, times, oplus, otimes, odot. 
- You can make the mathematics bold letters heavier or lighter (Math Weight axis)
- Horizontal arrows have additional variation (Arrow Length,  Arrow Head).  
- Integrals have addition variation (Integral Slant axis).

## Sample and Usage
[Somerville Guide (PDF)](test_documents/Somerville/context/somerville-guide/somerville-guide.pdf)

## Sample Documents
[M. Somerville, Mechanism of the Heavens (PDF)](test_documents/Somerville/context/mechanism%20of%20the%20heavens/mechanism.pdf)

[J. Ross, Unstable products of smooth curves (PDF)](test_documents/Somerville/context/unstableproductsofcurves/unstable_context.pdf)

[G. H. Hardy, A Course of Pure Mathematics (PDF)](test_documents/Somerville/context/Hardy_PureMathematics/hardy_context.pdf)

[The Stacks Project, Commutative Algebra (PDF)](test_documents/Somerville/context/stacks%20project/algebra_context.pdf)

[Jiří Lebl, Tasty Bits of Several Complex Variables (PDF)](test_documents/Somerville/context/svc/scv_context.pdf)

## About the Name
[Mary Somerville](https://en.wikipedia.org/wiki/Mary_Somerville) was a Scottish mathematician.

