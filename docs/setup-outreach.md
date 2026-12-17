# Setting up outreach

This guide takes you from a fresh install to the first email Hunter can send. Apart from one
box marked below, you do it in the dashboard's Setup page: say "Open the Hunter dashboard" and
Claude opens it.

No company has used Hunter yet. This guide comes from Hunter's code and tests, and from
Google's own documentation, linked where it is used. If a screen in Google Cloud looks
different from what is written here, Google has changed it; the names of the steps stay the
same.

You need:

- Claude Code with the Hunter plugin. Outreach is not in the Claude Desktop extension file.
- uv and git on the computer (see the box below).
- An email address to send from: a Google Workspace or Microsoft 365 address on a domain you
  own, an @gmail.com address, or an address at any other email provider.
- A postal address for the footer of every email.

## Before you start: uv and git

> [!IMPORTANT]
> **This one-time step needs a terminal command.** Hunter's plugin starts its two servers with
> [uv](https://docs.astral.sh/uv/). The first time outreach starts, uv downloads Sellbird's code,
> which outreach is built on, with git. uv's own installer is a command, so there is no way to
> do this step by clicking alone. You do it once.
>
> - **The easy way.** In Claude Code, say: "Install uv and git on this computer for Hunter."
>   Claude Code shows you each command and asks before it runs it.
> - **Yourself.** Follow uv's official page,
>   [Installing uv](https://docs.astral.sh/uv/getting-started/installation/), and git's,
>   [git-scm.com/downloads](https://git-scm.com/downloads). On a Mac, git comes with Apple's
>   Command Line Tools: the first time anything asks for git, macOS offers to install them in
>   its own window. Let it finish.
>
> Then quit Claude Code and open it again. The first start downloads Python, Sellbird's code and
> the other parts, and can take a few minutes. If the outreach tools are still missing, quit and
> open Claude Code once more. Ask "how's outreach going?": an answer means outreach is running.

## 1. Choose the address you send from

Hunter sends from one mailbox, and checks the domain of that
address. The domain is the part after the `@`.

**Use a separate domain for cold email.** This is common advice, not something Hunter has
measured. If your company's email is at `acme.example`, buy a second domain such as
`acme-mail.example` and send cold email from an address there. If people mark cold email as
spam, or the domain lands on a blocklist, your company's everyday email is not affected.

To send from that domain through Gmail, it needs a Google Workspace account (a paid Google
product). In Google Workspace's setup, Google shows the records to add at your domain
provider. Add these:

| Record | What it does | What Hunter does with it |
|---|---|---|
| **MX** | Lets the domain receive mail, so replies and bounces arrive | Nothing sends until it passes |
| **SPF**, a TXT record on the domain | Says which servers may send as the domain. For Google Workspace: `v=spf1 include:_spf.google.com ~all` | Nothing sends until it passes |
| **DKIM**, a TXT record Google gives you | Signs each email so receivers can check it came from you. Turn it on in the Google Admin console, under Gmail's email authentication, add the record it shows, then start authentication there | Checked and reported. It does not stop sending, but turn it on |
| **DMARC**, a TXT record at `_dmarc` on the domain (`_dmarc.acme-mail.example`) | Tells receivers what to do with mail that fails SPF and DKIM. Start with `v=DMARC1; p=none; rua=mailto:dmarc@acme-mail.example`, with your own domain | Nothing sends until it passes |

Hunter also reports the domain's age and whether it is on common blocklists. A domain under
30 days old is marked as too new for cold email, and under 90 days as young. Hunter does not
hold email for the age, but a new domain is better given a few weeks first.

**An @gmail.com address also works.** Its domain is Google's, so the records are already in
place. You skip the table above.

## 2. Connect your mailbox

In the dashboard, open **Setup**, then **Connect your mailbox**. Choose one of three ways.
Passwords are typed only in the dashboard window, never in chat.

**Google.** Hunter uses a sign-in app that you make in your own Google account. It is your own
app, so nobody at Google approves anything: the card, **Set up Google sign-in**, shows the steps
and takes about 5 minutes. After that it reads **Sign in with Google**, and Google's own sign-in
page opens. If the app is wrong, or a sign-in fails, **Change sign-in app** beside the button
opens the same steps again.

1. Make a Google Cloud project named Hunter, and turn on the Gmail API.
2. Set up the sign-in screen with the app name Hunter and your email, then choose the audience:
   - **Company email on Google Workspace:** choose **Internal**. Only your own organisation can
     sign in, and no warning or limit applies.
   - **An @gmail.com address:** choose **External**, then open **Audience** and click **Publish
     app**. An app left in Testing signs you out every 7 days (see
     [the 7-day limit](#the-7-day-limit-and-why-it-matters)). Google will warn that the app is
     not verified: it is your own app, so choose **Advanced**, then **Go to Hunter**.
3. Create the sign-in client of type **Desktop app**, and copy its **Client ID** and **Client
   secret** into the card's two fields. Click **Save**.

**Microsoft.** The card, **Set up Microsoft sign-in**, works the same way, in your own Microsoft
Entra account:

1. Register an app named Hunter for "Accounts in this organizational directory only", with the
   Redirect URI platform "Public client/native (mobile & desktop)" and the value
   `http://localhost:8766`.
2. On its **Authentication** page, set "Allow public client flows" to **Yes** and save.
3. Under **API permissions**, add the Microsoft Graph delegated permissions Mail.ReadWrite,
   Mail.Send, User.Read and offline_access. If your company needs an administrator to approve
   them, ask your IT team.
4. Copy the **Application (client) ID** and the **Directory (tenant) ID** from the Overview page
   into the card's fields, and click **Save**.

This app is for a work address on Microsoft 365. Personal Outlook, Hotmail and Live addresses
can't connect to Hunter yet: use a work address on Microsoft 365 or Google Workspace, or another
email.

**Other email.** For any other provider, type the address and an app password. An app password
is a separate password that gives one program access to your mailbox; your usual password is
not used. Hunter finds the mail servers from the address, tests the password, and only then
keeps it, in this computer's keychain. To make one:

- **Gmail:** Google Account, Security, 2-Step Verification, App passwords.
- **iCloud:** [account.apple.com](https://account.apple.com), Sign-In and Security, App-Specific
  Passwords.
- **Yahoo:** Account security, Generate app password.

The card shows a link to the right page once it knows your provider.

If you would rather not paste the two values, or want to connect Gmail from chat with a
downloaded file, see [Own Google client (advanced)](#own-google-client-advanced).

**Tip:** send cold email from a second domain, such as `acme-mail.example`, not your main one,
so a complaint never touches your main email.

## 3. Check your sending details

Once the mailbox is connected, the sending details are mostly filled in: your name and the
address you signed in as, a daily limit of 20, sending hours of 09:00 to 17:00 and your time zone.
Add the postal address and check the rest, then save. The domain is checked on its own: it reads
the MX, SPF, DKIM and DMARC records, the domain's age and common blocklists, and explains every
fix in plain words. **Nothing is sent until MX, SPF and DMARC pass.** DNS changes can take from
minutes to a day to show; the card has a button to check again. The check counts for 30 days.

When everything is green, the card offers **Start sending**. The details below explain each
setting.

### The sending details

You can also say "Set up outreach" and do this in chat. Claude first shows a short checklist of cold email rules, such as stopping
at once when someone opts out and checking whether the countries you email need consent first.
It is not legal advice. Claude then asks for:

- **The sender's name,** as it appears on each email.
- **The address** you send from (step 1).
- **A postal address** for the footer. Every email ends with it and a plain opt-out line. Cold
  email law in many places requires one. It is printed on every email, so use a business address
  you receive mail at, not a home address you would rather keep private.
- **A daily limit,** from 1 to 50 emails a day. The default is 20.
- **Sending hours,** 09:00 to 17:00 unless you choose others. Emails go on weekdays, inside
  those hours in each recipient's own time zone.
- **Your time zone,** as a name like `America/Denver` or `Europe/London`.

Claude shows a preview of the settings, and saves them after your yes. The preview also says
whether the SMTP check is on: to grade an address at a company with its own small mail server,
Hunter asks that server from your computer's internet address whether the address exists.
Nothing is sent, but that server sees your address. Say if you want it off; see
[the SMTP check](outreach.md#find-the-person). With the SMTP check off and no paid
email-checking key, a named person's guessed address can almost never be confirmed. Hunter then
emails the address the company publishes on its own site, such as `hello@` or `contact@`, and a
company that publishes none waits. Your do-not-contact list only grows when you save
settings; to take an entry off, name it, and the preview lists each one removed.

### The daily ramp

A new sender that suddenly sends many emails looks like spam to the receiving servers. So the
limit ramps up: 5 emails on the first day, then 2 more each day, until it reaches your daily
limit. Days are counted from the day you save the settings, weekends included. With the
default limit of 20, the ramp reaches 20 on the ninth day.

## 4. The first batch

Setup is done. Next, Claude proposes 3 to 8 fit checks for you to approve, then a GTM plan: who
to look for, what to say, and how to split each batch. With no won deals in Hunter yet, the plan comes from your own website and a few
sentences, in your words, on who you sell to. Then Hunter finds companies, Claude checks each
one's fit from its own website, and drafts the emails with you. Nothing goes out until you
approve it in one preview. The details are in [Outreach](outreach.md#the-gtm-plan).

The background sender starts only after you approve starting it. On a Mac it is then started
at login, so it keeps sending at the approved times while Claude Code is closed. Starting it at
login on Windows and Linux is not built. When the computer
is off, nothing is sent. After Hunter is updated, the login item can point at the old copy;
"how's outreach going?" then says to start the sender again, and Claude previews it.

## Own Google client (advanced)

This path is for people who would rather download a sign-in file than paste two values into the
dashboard. Hunter has no Google account of its own. You create a sign-in client in your own Google
account, once. It lets Hunter, on your computer, send from your address and read your inbox
for replies. Do this in your browser at [console.cloud.google.com](https://console.cloud.google.com),
signed in as the address you will send from.

1. **Create a project.** Use the project menu at the top, then **New project**. Any name will do.
2. **Turn on the Gmail API.** Go to **APIs and services**, then **Library**, search for
   **Gmail API**, and click **Enable**.
3. **Set up the consent screen.** Go to **Google Auth platform** (older screens call it the
   **OAuth consent screen**). If it says it is not configured yet, click **Get started**.
   Give an app name (for example "Hunter for me") and your own address as the support email.
   - **With a Google Workspace address,** choose the audience **Internal**. Only people in your
     own organisation can sign in, and none of the next two points applies.
   - **With an @gmail.com address,** choose **External**. Then open **Audience** and choose how
     to deal with the 7-day limit below. Either click **Publish app**, so the status reads
     **In production**, or leave it in **Testing**, add your own address under **Test users**,
     and sign in again every week.
   - Finish with your contact address and agree to Google's user data policy.
4. **Create the client.** Go to **Clients** (older screens: **Credentials**, then
   **Create credentials**, then **OAuth client ID**). Click **Create client**, choose the
   application type **Desktop app**, give it any name, and click **Create**.
5. **Download its file.** Click the download button next to the new client. You get a JSON
   file whose name starts with `client_secret`. Leave it in your Downloads folder.
6. **Connect.** Gmail connects only once the settings are saved; in chat, Claude asks
   for them first. Then say "Connect Gmail" and tell Claude where the file is. Your browser
   opens Google's sign-in. Sign in as the same address you saved in the settings, within five
   minutes. Hunter asks for one permission, `gmail.modify`, which covers sending and reading
   your inbox for replies, bounces and opt-outs. On a Mac, the keychain may ask to let Hunter
   store it: allow it.

You do not need to add scopes on the **Data access** page; Hunter asks for `gmail.modify`
when you sign in. If Google asks for one anyway, add
`https://www.googleapis.com/auth/gmail.modify`.

**Keep the file out of Git.** The file holds your client's secret. Do not put it in a project
folder or a repository, and never commit it. Once Gmail is connected, Hunter keeps what it needs
in this computer's keychain, and you can delete the downloaded file.

### The 7-day limit, and why it matters

Google's documentation says that a client whose consent screen is **External** and whose
publishing status is **Testing** gets a sign-in that expires after 7 days, unless it asks only
for your name, email address and profile
([Google: refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration)).
Hunter asks for Gmail, so the limit applies. A week after you connect, Gmail stops answering
Hunter.

Hunter fails safe when that happens. Nothing is sent without a working sign-in. A failed inbox
read sends nothing that cycle, and three Gmail failures in a row pause sending with the reason.
Sending also pauses if your inbox could not be read for over six days. To start again: say
"Connect Gmail" and sign in, then ask Claude to resume outreach (it shows a preview first).

To avoid it:

- **With a Google Workspace address,** choose **Internal** when you set up the sign-in screen. The limit does not apply.
- **With an @gmail.com address,** click **Publish app** when you set up the sign-in screen. Google then shows a "Google
  hasn't verified this app" screen when you sign in. The app is your own: click **Advanced**,
  then go on to your app. Google's documentation says such an app is limited to 100 new users,
  which is more than one person needs
  ([Google: unverified apps](https://support.google.com/cloud/answer/7454865)).
- **Or stay in Testing** and say "Connect Gmail" once a week.

These are Google's rules as documented when this guide was written. Please check that Gmail is
still connected eight days after you first connect.

## If something goes wrong

- **The outreach tools do not appear.** See the box at the top: uv and git must be installed,
  then quit Claude Code and open it again.
- **"That file is not a Desktop app sign-in client."** The client in the advanced path was made with
  another application type. Make a new one of type **Desktop app**.
- **Google did not confirm the address.** You signed in as a different address from the one in
  the settings, or took longer than five minutes. Connect again from Setup, or say "Connect Gmail" for the advanced path.
- **Gmail stopped about a week after connecting.** Your client is still in **Testing**. See
  [the 7-day limit](#the-7-day-limit-and-why-it-matters).
- **Nothing is sending.** Ask "how's outreach going?". Every held email has its reason.

More: [Troubleshooting](troubleshooting.md#outreach).
