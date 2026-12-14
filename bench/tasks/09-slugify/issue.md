slugify produces ugly slugs

- `slugify("Hello -- World!")` returns `"hello----world"`. Runs of separators should become
  a single hyphen: `"hello-world"`.
- Accented letters are turned into hyphens: `slugify("Café Déjà Vu")` returns `"caf--d-j--vu"`.
  They should be converted to plain ASCII letters: `"cafe-deja-vu"`.
