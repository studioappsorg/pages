# Pages on its own

Pages works by itself or behind StudioHub. Behind StudioHub, the hub looks after signing in, people, the business's details and sending email. On its own, Pages does all of that itself (from 0.38), in two places in the top bar: **Owner**, for owners, and **your name**, for your own settings.

## Setting it up

**Owner** is in the **Manage** menu, in the top bar.

1. **Owner → Email.** Fill in your mail server once: your host's, or a service such as Amazon SES, Postmark or Mailgun. Press Save, then **Send a test**. It's used for invitations, password resets, and messages from every website's contact forms.
2. **Owner → Business.** Your name, a logo for light backgrounds and one for dark, an accent colour, an email footer, and links to your terms and privacy policy. These are for the sign-in page and Pages' emails. Each website's own look is in Design → Brand.
3. **Owner → People → Add a person.** Give their email, what they can do and on which site. They're emailed a link to choose their own password, which works once, for 7 days. If email isn't set up, you're given the link to pass on.
4. **On each site, Settings → Email.** Say where that site's messages go. A site can still have a mail server of its own.

## Signing in

- The email first, then the password. The server only takes the password after the first step, and not faster than a person could type it: a measure against bots.
- **Keep me signed in** lasts 30 days from the last use. Without it, the sign-in ends when the browser closes, or after 12 hours without use.
- **Forgotten your password?** emails a link that works once, for an hour. The page answers the same whether or not the email is someone's here.
- **Two-step sign-in**, under your name → Account: an authenticator app, passkeys, and ten recovery codes. A passkey can also sign in by itself.
- **Locked out?** An owner can turn off someone's two-step sign-in in Owner → People. On the server, `pages reset-password EMAIL` and `pages reset-two-step EMAIL` do it for an owner.

Passkeys belong to Pages' own address. If that address changes, people add their passkeys again.

## Emails

**Owner → Email designs** has every email Pages writes: the invitation, the password reset, and a message from a website. Click one to change its words, see it in light, dark and plain text, and send yourself a test. **Reset to default** brings the original back. The logos travel inside each email, so they show straight away.

## How Pages looks to you

**Appearance**, the palette button in the top bar: light, dark or matching your device, the backgrounds, an accent colour, text size, and which side buttons sit. It's kept for you on the server, so it follows you to another browser. Only you see it.

## What's kept where

Everything here is in the main database, `data/pages.db`, so the daily backup includes it. Passwords and codes are kept only as hashes. The mail password and authenticator keys are encrypted with the install's key, `data/secret.key`.
