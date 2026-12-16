// Text kept identical to app/templates/privacy.html: Google compares the policy with the app, and
// tests/legal.test.ts fails if the two drift.
export function PrivacyContent({ days }: { days: number }) {
  return (
    <>
      <h1>Privacy Policy</h1>
      <p className="meta">Effective 2 November 2026 &middot; Last updated 16 December 2026</p>
      <p>This policy explains what information Beyric Note Taker collects, how we use it, who we share it with, and the choices you have. It applies to our website, web app and emails.</p>

      <h2 id="who">Who we are</h2>
      <p>Beyric Note Taker is operated by Beyrichq LTD ("Beyric", "we", "us"), Lagos, Nigeria. We are the data controller for account and usage information. For meeting content that our users record, we act on behalf of the user who sent the note taker, and that user decides what is recorded.</p>
      <p>Questions about this policy or how we handle your information go to <a href="mailto:privacy@beyrictech.com">privacy@beyrictech.com</a>.</p>

      <h2 id="collect">Information we collect</h2>
      <h3>Information you give us</h3>
      <ul>
        <li>Account details: your name and email address, and a password (stored only in hashed form) or, if you sign in with Google, your Google account identifier. If you connect Outlook, we also keep an identifier that Microsoft gives your account (a tenant and user identifier) and the email address of that Microsoft account. We also keep a count of the hours of meetings recorded for your account, and, if you join the waiting list, your email address.</li>
        <li>Settings and content you create: notes templates and vocabulary terms, which belong to the workspace they are made in (see Workspaces and teams below), and, for each workspace you use, the name your note taker uses and your rules for joining meetings. From each set of notes we also keep the lists of decisions, open questions and Please check items it contains, so you can search and tick them off, and, for a Please check item about a name or term that may have been misheard, the word as it was transcribed. From the action items we keep tasks: a short title, who it is assigned to, a due date, a status and a short quote from the transcript that shows where it came from, and any tasks you add yourself.</li>
        <li>Messages you send us, such as support requests.</li>
        <li>Recipes you write, and the brief of a team: reference text, such as prices, terms and house style, that an owner or admin writes for the documents the team makes. If you import a file (Word, PDF, text or Markdown) into a brief, we read its text in memory and show it to you to review; the file itself is not stored, only the text you choose to save.</li>
        <li>When you share notes by email: the names and email addresses of the people you send them to, and the optional message you write, kept with the meeting so you can see who it went to.</li>
      </ul>
      <h3>Meeting content</h3>
      <p>When you send the note taker to a meeting, we collect:</p>
      <ul>
        <li>Audio from the meeting and, where the platform provides it, the display names of participants and who was speaking.</li>
        <li>The transcript produced from that audio.</li>
        <li>Notes, summaries, decisions and action items produced from the transcript.</li>
        <li>Documents you make from meetings (a follow-up email, a proposal, a status report, a study guide, a board and so on): the text of each draft, the lines or meetings it was drafted from, your own edits to it, and the team you shared it with if you share it. A draft is stored in our database, like notes. A draft you share with your team can be read by every member of that team, including a member who cannot open the meeting it was made from: they see the words of the draft, not the meeting.</li>
        <li>Meeting details such as the platform, meeting link or ID, date, time and duration.</li>
        <li>Files you export (a PDF or Word file of your notes, and of the transcript if you choose it) are built when you ask and are not stored.</li>
      </ul>
      <p>We do not record video or screen sharing. Our meeting-bot service keeps debugging data that can include screenshots; see Who we share information with.</p>
      <h3>Workspaces and teams</h3>
      <p>Your account has a personal workspace that only you can use. You can also create team workspaces, including a class workspace for a school (a team with a lecturer who owns it and students who join as members), and be invited to other people's, and you can belong to several workspaces at once. Each workspace keeps its own meetings, tasks, notifications, note templates, vocabulary, calendar connection and settings, and the app shows you only the workspace you are in. Ask Beyric searches only the meetings of that workspace that you may read. Your name, email address, password, plan and recording hours belong to you, not to a workspace. In a team workspace, the owners and admins write the templates and vocabulary, and every meeting recorded there is written with them. People in a team can see tasks assigned to them, including a short quote from the meeting, and any meeting that is shared with, or moved to, that team. A meeting you record in your personal workspace is private to you. A meeting you record in a team workspace is shared with the team's members from the start when the team's setting to share new meetings is on (it is on for every team workspace, and an owner or admin can turn it off); you can choose Keep private on any meeting, and then only you can read it, even though it is filed in the team's workspace. Meetings recorded before 25 November 2026 stay exactly as they were: private to you unless you shared or moved them. When you share a meeting with a team, its members can read it, and you can stop sharing at any time. When you move a meeting to a team, the meeting belongs to the team: its members can read it, and the team&apos;s owners and admins can change or delete it. A moved meeting stays with the team even if you leave the team or close your account. If you are the only member of a team when you close your account, the team and the meetings moved to it are deleted with your account. If you close your account, your name and email address are removed from it and it is shown as from a "Former member". The app asks you to confirm before you move a meeting. If you leave a team or an owner or admin removes you, you lose access to its workspace at once, your calendar connection in it is disconnected and the meetings it had planned there are cancelled, and what you recorded there and kept as your own goes back to your personal workspace, private to you; a meeting that was moved to the team stays with it. The owner of a team workspace can delete it once nobody else is in it. We keep the name and email address you enter for an invitation until it is accepted, cancelled or expires.</p>
      <h3>Information collected automatically</h3>
      <ul>
        <li>Server logs, which include your IP address, the pages you request and the time of each request. We use them to run and secure the service.</li>
        <li>One cookie that keeps you signed in, described under Cookies below.</li>
      </ul>

      <h2 id="google">Google user data</h2>
      <p>If you connect your Google account, we ask only for the access the features below need, and Google shows you each permission before you agree.</p>
      <p>If you sign in with Google, we receive your name, email address and Google account identifier, and nothing else, unless you also connect your calendar.</p>
      <ul>
        <li><strong>Google Calendar:</strong> we read your upcoming events and keep, for each one, its title, start and end time, video-meeting link and platform, its status and type, whether it repeats or lasts all day, its identifiers in your calendar, whether you organise it, whether its organiser is in your own Google Workspace, how many people are invited and your own reply. We read an event's description and location only to find a meeting link, and do not keep them. We do not keep the email addresses of the people invited. We use this only to decide which meetings to join, following the rules you choose, and to show your upcoming meetings in the app. We do not create, change or delete calendar events. We delete our copy of an event two days after it ends. When the note taker joins an event, its title and meeting link are kept with that meeting until the meeting is deleted: the title is shown in the app and in messages about the meeting, and is sent to OpenAI when someone asks for a document made from that meeting. A notice or email about a meeting the note taker could not record may also carry the title. You connect a calendar to one workspace, and you may connect the same account to more than one workspace; when the same meeting is on the calendars of several of your workspaces, the note taker joins it once, in the workspace you chose for it or, until you choose, the one you connected first.</li>
      </ul>
      <p>Beyric Note Taker's use and transfer of information received from Google APIs to any other app will adhere to the <a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</a>, including the Limited Use requirements. In particular:</p>
      <ul>
        <li>We use Google user data only to provide and improve the features described above, which you can see in the app.</li>
        <li>We do not transfer Google user data to others except as needed to provide those features, for security, to comply with the law, or as part of a merger or sale with your notice.</li>
        <li>We do not use Google user data for advertising, and we do not sell it.</li>
        <li>We do not use Google user data to develop, improve or train generalised artificial intelligence or machine learning models.</li>
        <li>People at Beyric do not read Google user data unless you ask us to for support, it is needed for security or to investigate abuse, or the law requires it.</li>
      </ul>
      <p>You can disconnect at any time by revoking access at <a href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</a> or by asking us to remove it. When you disconnect, or leave the workspace it is connected to, we stop reading your calendar for that workspace and delete the calendar data we hold for it; Google access itself is revoked only when none of your other workspaces still uses the same account.</p>

      <h2 id="microsoft">Microsoft user data</h2>
      <p>If you connect your Outlook calendar, we ask only for the access the feature below needs, and Microsoft shows you each permission before you agree.</p>
      <ul>
        <li><strong>Outlook calendar:</strong> we read the title, start and end time, whether you are the organiser, your reply, the number of attendees (not their addresses) and the meeting link of events on your main Outlook calendar. We read an event's description and location only to find its meeting link, and do not keep them. We use this only to decide which meetings to join, following the rules you choose, and to show your upcoming meetings in the app. We do not create, change or delete calendar events.</li>
      </ul>
      <p>We handle Microsoft user data under the same rules as Google user data above: we use it only to provide this feature, we do not sell it or use it for advertising, we do not use it to train artificial intelligence models, and people at Beyric do not read it unless you ask us to for support, it is needed for security or to investigate abuse, or the law requires it.</p>
      <p>You can disconnect Outlook in the app, which deletes the calendar data we hold for that workspace and our stored Microsoft access credential for it; leaving the workspace does the same. Microsoft does not let us withdraw that permission for you: to remove Beyric from your Microsoft account, remove it in your Microsoft account's app permissions.</p>

      <h2 id="use">How we use your information</h2>
      <ul>
        <li>To provide the service: joining meetings, recording audio, and producing transcripts and notes for you.</li>
        <li>To apply your templates and vocabulary so notes follow your format and spell names correctly.</li>
        <li>To send service emails, such as account verification, password resets, waiting-list and team invitations and notices that an address already has an account, an email when the notes of a meeting you sent the note taker to are ready, and an email to a teammate listing the tasks from a meeting that were assigned to them, and an email with a meeting's notes to the people you choose to share them with. You can turn these emails off for yourself in Settings, under Email preferences, and stop emails to the people your own tasks are assigned to under Tasks.</li>
        <li>To keep the service secure, prevent abuse and fix problems.</li>
        <li>To meet legal obligations and enforce our Terms of Service.</li>
      </ul>
      <p>We do not sell your personal information, and we do not use your meeting content for advertising. We do not use your meeting audio, transcripts or notes to train artificial intelligence models, OpenAI says data sent through its API is not used for training, and Skribby says it uses only transcription companies that do not train on customer audio (see below).</p>

      <h2 id="share">Who we share information with</h2>
      <ul>
        <li><strong>Skribby</strong>, a meeting-bot service run by Alianza, is the software that joins your meeting as the note taker. It receives the meeting link and, while it is in the call, the audio of the meeting and the display names of the participants and who is speaking. It records the meeting, makes its own transcript with speaker names, and hands us the recording and that transcript. After we have fetched the audio and saved the speaker names, we ask Skribby to delete its copy of the recording and transcript, and we try again until it no longer holds them. We also ask it to delete them when you delete a meeting or close your account. Skribby says its default for keeping recordings is one week, and that it keeps technical debugging data, including screenshots, for 30 days whatever deletion request is made. We cannot remove that debugging data, and Skribby does not say what the screenshots show. Skribby lists its own sub-processors, and where it processes data, on its <a href="https://skribby.io/sub-processors">sub-processors page</a>, and describes its practices in its <a href="https://skribby.io/privacy-policy">privacy policy</a>.</li>
        <li><strong>ElevenLabs</strong>, in the United States, is the transcription company Skribby currently uses for its transcript. It receives the meeting audio from Skribby, not from us, and returns text with the speakers marked, which we use to tell who spoke. Skribby says it uses only transcription companies that do not train on customer audio or transcripts, and also says ElevenLabs does not currently offer a zero-retention or deletion option, so ElevenLabs keeps what it received on its own schedule, which we do not control and have not been given. The company Skribby uses can change.</li>
        <li><strong>OpenAI</strong>, in the United States, receives the meeting audio after we download it from Skribby and turns it into our transcript. It also receives text from the transcript and notes, to write the notes, to read the action items to find who took each one and by when, to check the notes against the transcript for names and terms that may have been misheard, to correct the spelling of terms in your vocabulary, to translate notes and transcripts when you ask, to find topics that keep coming up in a team&apos;s meetings, and to answer questions you ask in Ask Beyric (it receives short passages of the meetings you may read), and to write the documents you ask for (it receives the transcript, or the notes, decisions, tasks and open questions, of the meetings you choose, with each meeting's title, which for a meeting joined from your calendar is the event's title, and the brief of your team if you use it). Under OpenAI&apos;s API terms, data sent through its API is not used to train its models. OpenAI says that by default it keeps API requests and responses in abuse-monitoring logs for up to 30 days, a copy we do not control.</li>
        <li><strong>Resend</strong> sends our service emails (account verification, password resets, waiting-list and team invitations, notices that an address already has an account, notes-ready emails and task assignment emails). It receives the email address and, if given, the name on each of those emails, and their content, which includes one-time links and, in a notes-ready email, a short extract of your notes (the summary, decisions, action items and open questions) and, in a task email, the titles and due dates of the tasks assigned to the recipient. An email about a meeting also carries that meeting&apos;s name. In an email of shared notes it delivers to the people you choose the same extract of your notes, the message you wrote, and any PDF, Word or transcript file you attached, in the language you picked.</li>
        <li><strong>Slack</strong>, only if an owner or admin of your team connects it in Settings. After the notes of a meeting you have shared with your team are written, we send one message to the Slack channel the team chose with the meeting&apos;s name, a link to it, and the title and owner name of each task taken from it. Slack is in the United States and is not sent audio, transcripts or notes. The webhook address you paste is encrypted before it is stored, is never shown again, and is deleted when you disconnect.</li>
        <li><strong>Linear</strong>, only if an owner or admin of your team connects it in Settings. For each task taken from a meeting you have shared with your team, we create an issue in the Linear team they chose, with the task's title, due date, the owner's name and a link to the meeting in Beyric. Linear is in the United States and is not sent audio, transcripts or notes. The personal API key you paste is encrypted before it is stored, is never shown again, and is deleted when you disconnect; issues already created stay in Linear.</li>
        <li><strong>Contabo</strong> hosts our server, in France.</li>
        <li><strong>Cloudflare</strong> provides our domain's DNS and may carry traffic to the site.</li>
        <li><strong>Meeting and calendar platforms</strong> (Google, Microsoft and Zoom), as needed to join meetings and to read calendar events you have authorised.</li>
        <li><strong>Authorities</strong>, when required by law or court order, or to protect the rights, safety or property of Beyric, our users or others.</li>
        <li><strong>A buyer or successor</strong>, if Beyric is involved in a merger, acquisition or sale of assets, subject to this policy.</li>
      </ul>
      <p>The software that joins meetings is run by Skribby, not by us. The audio of a meeting therefore reaches Skribby, and the transcription company it uses, before it reaches our server.</p>

      <h2 id="recording">Recording and participant notice</h2>
      <p>The note taker appears in the meeting's participant list while it records. Recording laws differ by country and state, and some require the consent of everyone in the conversation.</p>
      <p>If you use Beyric Note Taker, you are responsible for telling participants that the meeting is being recorded and for getting any consent the law requires. Any participant can ask the host to remove the note taker, and recording stops when it leaves.</p>
      <p>If you took part in a meeting recorded by one of our users and want a copy of, or changes to, information about you, contact that user first. You can also write to us and we will help.</p>

      <h2 id="retention">How long we keep information</h2>
      <ul>
        <li>Meeting audio: deleted automatically {days} days after the meeting.</li>
        <li>Copies held by Skribby, ElevenLabs and OpenAI: we ask Skribby to delete the recording and transcript once we have fetched them, and again when you delete a meeting or close your account. Skribby keeps technical debugging data, including screenshots, for 30 days, and that data does not follow those requests. ElevenLabs and OpenAI keep what they received on their own schedules (see Who we share information with). Deleting a meeting or closing your account starts our deletion, but does not remove these vendor copies at once.</li>
        <li>Transcripts and notes, and the lists of decisions, open questions, Please check items and tasks taken from them: kept until you ask us to delete them or close your account. When a meeting is deleted, everything taken from it is deleted with it: its transcript, notes, translations, the record of who you shared it with, decisions, open questions, Please check items and tasks, and its audio. The hours it counted stay counted. Meetings you moved to a team are an exception: they stay with the team when you close your account, until the team&apos;s owner or an admin deletes them, or the team is deleted. A team whose only member closes their account is deleted with it, and so are the meetings moved to it. If a team is deleted, its tasks, projects, recurring meetings, integrations and settings are deleted with it, and a meeting in it goes back to the person who recorded it, private to them and in their personal workspace, if their account still exists, and is otherwise deleted with the team. Meetings you only shared with a team are deleted when you close your account, as before.</li>
        <li>Documents made from meetings: kept until you discard them or close your account. When a meeting is deleted, the drafts made from that meeting alone are deleted with it. A document made from several meetings stays while at least one of them does; its link to a deleted meeting then reads as not available, but the words of the draft itself, which may repeat what that meeting said, stay until you discard it. Stopping sharing a draft, or leaving a team, ends that team&apos;s access at once.</li>
        <li>Calendar data: we keep only what is needed for upcoming meetings, and delete it when you disconnect your calendar.</li>
        <li>Account information: kept while your account is active and deleted within 30 days of closing it, except where the law requires us to keep records. When an account is closed, the account is erased. We keep only an empty record with no name or email address, so that meetings moved to a team remain linked to a "Former member".</li>
        <li>An account whose email address is not confirmed within 48 hours is deleted.</li>
        <li>Waiting list: your email address is kept until you are invited and sign up, or you ask us to remove it.</li>
        <li>Hours counted: when an account is deleted, we keep only the number of recorded hours counted for it, with a one-way fingerprint of the email address, so that signing up again does not reset the pilot's hours limit.</li>
        <li>Mail log: the address, kind and time of each email we send, without its content, for 30 days.</li>
        <li>Do-not-mail list: if an email to an address bounces or is reported as spam, we keep a one-way fingerprint of the address, and not the address itself, so that we do not mail it again.</li>
        <li>Backups: database backups are deleted after 14 days.</li>
      </ul>

      <h2 id="security">Security</h2>
      <p>Traffic to the site is encrypted with TLS. Access to the server is limited to the people who run it, and secrets are kept out of our code. Calendar access credentials are encrypted before they are stored, and the encryption key is kept apart from the database and its backups. Our administrator can see account details (name, email, status and hours used) and, if you ask for help signing in, can create a one-time password reset link for your account, which would give access to it. You are notified in the app when this happens, and the action is logged. The administrator's account screens do not show your meetings or notes. No system is completely secure. If a personal data breach affects you, we will tell you and the relevant authorities as the law requires.</p>

      <h2 id="transfers">International transfers</h2>
      <p>Our server is in France. OpenAI may process meeting audio and transcripts, ElevenLabs meeting audio, and Resend the email addresses and names it sends mail to, in the United States. Skribby&apos;s own list says its meeting bots can run in Europe, the United States or Japan, depending on the meeting. When personal data leaves Nigeria, the UK or the European Economic Area, we rely on the safeguards those laws allow, such as standard contractual clauses in our providers' terms.</p>

      <h2 id="legal">Legal bases for processing</h2>
      <p>Where data protection laws such as the Nigeria Data Protection Act 2023, the GDPR or the UK GDPR apply, we rely on:</p>
      <ul>
        <li>Performance of a contract, to provide the service you signed up for.</li>
        <li>Legitimate interests, to secure and maintain the service, where those interests are not overridden by your rights.</li>
        <li>Consent, where we ask for it, such as when you connect your Google account or your Outlook calendar. You can withdraw it at any time.</li>
        <li>Legal obligation, where the law requires us to keep or disclose information.</li>
      </ul>

      <h2 id="rights">Your rights and choices</h2>
      <p>Depending on where you live, you may have the right to access, correct or delete your information, to receive a copy of it, to restrict or object to some processing, to withdraw consent, and to complain to a data protection authority such as the Nigeria Data Protection Commission.</p>
      <p>To use any of these rights, email <a href="mailto:privacy@beyrictech.com">privacy@beyrictech.com</a>. We will reply within 30 days and may need to confirm your identity first.</p>
      <p>Anyone who receives notes you shared can stop all notes email from Beyric Note Taker to their address with the link at the bottom of that email. We then keep a one-way fingerprint of the address so that we do not mail it again.</p>

      <h2 id="children">Children</h2>
      <p>Beyric Note Taker is not meant for children under 16, and we do not knowingly collect their information. If you believe a child has given us personal information, contact us and we will delete it.</p>

      <h2 id="cookies">Cookies</h2>
      <p>We use one strictly necessary cookie to keep you signed in and to protect forms against forgery. We do not use analytics or advertising cookies.</p>

      <h2 id="changes">Changes to this policy</h2>
      <p>We may update this policy from time to time. The date at the top shows when it last changed.</p>

      <h2 id="contact">Contact us</h2>
      <p>Beyrichq LTD, Lagos, Nigeria. Email: <a href="mailto:privacy@beyrictech.com">privacy@beyrictech.com</a>.</p>
    </>
  );
}
