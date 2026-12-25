-- An image's version for dark mode (0.43), by address: the site shows `dark` in its place, wherever
-- the image is used, when the page is dark. Either can be a library image, one of the template's
-- own (assets/…) or an https address.
CREATE TABLE dark_images (
  image TEXT PRIMARY KEY,
  dark TEXT NOT NULL
);
