-- The Sharp template's footer can have a logo of its own, like the other footers (0.41). A site keeps
-- its own copy of its template's sections, so the copies already in use are changed here. One that
-- was changed by hand no longer has these words, and is left alone.
UPDATE components SET
  version = '1.1.0',
  definition = replace(replace(replace(definition,
    '"id": "sharp/footer", "version": "1.0.0"', '"id": "sharp/footer", "version": "1.1.0"'),
    '"fields": [{"key": "text", "type": "text", "label": "A line about you"', '"fields": [{"key": "logo", "type": "image", "label": "Logo (optional)", "help": "For this page only. Left empty, the footer shows your logo from Design → Brand, or the site''s name if there isn''t one"}, {"key": "text", "type": "text", "label": "A line about you"'),
    '{{#if brand.logo}}{{> logo}}{{else}}{{site.name}}{{/if}}',
    '{{#if logo}}<img class=\"ps-logo\" src=\"{{logo}}\" alt=\"{{site.name}}\" height=\"32\">{{else}}{{> logo}}{{/if}}')
WHERE id = 'sharp/footer' AND version = '1.0.0'
  AND instr(definition, '"id": "sharp/footer", "version": "1.0.0"') > 0
  AND instr(definition, '"fields": [{"key": "text", "type": "text", "label": "A line about you"') > 0
  AND instr(definition, '{{#if brand.logo}}{{> logo}}{{else}}{{site.name}}{{/if}}') > 0;
