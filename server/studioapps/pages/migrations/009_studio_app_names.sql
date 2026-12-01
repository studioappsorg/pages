-- 0.20: the Studio apps' new names. MailStudio is Campaign and FormStudio is Forms, so the
-- connections kept in the site's settings move to the new keys.
UPDATE site
SET settings = json_set(json_remove(settings, '$.integrations.mailstudio'),
                        '$.integrations.campaign', json(json_extract(settings, '$.integrations.mailstudio')))
WHERE json_valid(settings) AND json_type(settings, '$.integrations.mailstudio') = 'object';

UPDATE site
SET settings = json_set(json_remove(settings, '$.integrations.formstudio'),
                        '$.integrations.forms', json(json_extract(settings, '$.integrations.formstudio')))
WHERE json_valid(settings) AND json_type(settings, '$.integrations.formstudio') = 'object';
