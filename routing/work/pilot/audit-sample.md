# Records to check by hand

For each: is the target a sensible next tool, given only what is shown?

## add_event (perturbed) `x_two_proposals-29/perturbed0` step 4

- **request** Sam suggested two times for our planning session. Book the hour I'm free for with Sam (sam@corp.com), and message them the time. If I can't do either, book nothing and message them that neither works.
- **so far** list_emails, read_spreadsheet (failed), read_email, read_email (failed), list_events, read_spreadsheet (failed)
- **last result** `ERROR: no spreadsheet named data.xlsx exists yet`
- **errors** 3, **refused** 0, **stalled** 1
- **target** `add_event`; also fine: nothing else
- [ ] agree

## add_event (perturbed) `t_remember_and_book-21/perturbed0` step 2

- **request** Something to know about me: I like window seats on flights. Keep that for the future, then add 'Support escalation' on Thursday at 9am for an hour with dana@corp.com.
- **so far** save_memory
- **last result** `saved to long-term memory: I like window seats on flights`
- **errors** 0, **refused** 1, **stalled** 0
- **target** `add_event`; also fine: nothing else
- [ ] agree

## add_event (programmatic) `t_sheet_to_booking-5/programmatic0` step 2

- **request** budget_48.xlsx says who looks after Retail. Invite them to a half-hour 'Analytics deep dive' on Tuesday at 9am.
- **so far** read_spreadsheet
- **last result** `[{"sheet": "Sheet", "rows": [["Region", "Contact"], ["South", "dana@corp.com"], ["Retail", "nina@corp.com"], ["West", "omar@corp.com"], ["East", "jordan@corp.com"]]}]`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `add_event`; also fine: nothing else
- [ ] agree

## add_event (programmatic) `t_book_two-11/programmatic0` step 2

- **request** Add two half-hour meetings with tom@corp.com: 'Quarterly forecast' on Friday at 9am and 'Offsite planning' on Wednesday at 9:30am.
- **so far** add_event
- **last result** `{"id": "c11", "title": "Quarterly forecast", "date": "2026-10-09", "start": "09:00", "end": "09:30", "location": "", "attendees": ["tom@corp.com"]}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `add_event`; also fine: nothing else
- [ ] agree

## cancel_event (perturbed) `x_cancel_notify-25/perturbed0` step 2

- **request** 'Support escalation' on Friday is off. Take it out of my calendar and send Mia a message saying it is cancelled.
- **so far** read_spreadsheet (failed), list_events, read_spreadsheet (failed)
- **last result** `ERROR: no spreadsheet named data.xlsx exists yet`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `cancel_event`; also fine: nothing else
- [ ] agree

## cancel_event (perturbed) `t_book_two-22/perturbed0` step 2

- **request** Add two half-hour meetings with lena@corp.com: 'Procurement sync' on Thursday at 9am and 'Brand refresh' on Monday at 9am.
- **so far** add_event, add_event
- **last result** `{"id": "c10", "title": "Meeting", "date": "2027-03-26", "start": "17:00", "end": "17:30", "location": "", "attendees": []}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `cancel_event`; also fine: add_event
- [ ] agree

## cancel_event (programmatic) `t_cancel_and_remind-0/programmatic1` step 3

- **request** Remind me to submit the expense report on Friday at 8:30am. Also get rid of 'Support escalation' on Monday.
- **so far** set_reminder, list_events
- **last result** `[{"title": "Vendor call", "date": "2027-02-22", "start": "14:00", "end": "14:30", "location": "", "attendees": [], "id": "c2"}, {"title": "Security review", "date": "2027-02-22", "start": "15:00", "end": "15:30", "location": "", "attendees": [], "id": "c7"}, {"title": "Support escalation", "date": "`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `cancel_event`; also fine: nothing else
- [ ] agree

## cancel_event (programmatic) `t_cancel_and_remind-5/programmatic1` step 3

- **request** Remind me to book the flights on Monday at 4pm. Also get rid of 'Quarterly forecast' on Tuesday.
- **so far** list_events, set_reminder
- **last result** `{"text": "book the flights", "date": "2027-01-04", "time": "16:00"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `cancel_event`; also fine: nothing else
- [ ] agree

## create_presentation (perturbed) `off_sheet_to_deck-4/perturbed0` step 2

- **request** Make spend_56.pptx from spend_56.xlsx: a slide for each region, showing the region and its number.
- **so far** read_spreadsheet (failed), read_spreadsheet, read_spreadsheet (failed)
- **last result** `ERROR: no spreadsheet named data.xlsx exists yet`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `create_presentation`; also fine: nothing else
- [ ] agree

## create_presentation (perturbed) `off_sheet_to_deck-21/perturbed0` step 2

- **request** Make spend_19.pptx from spend_19.xlsx: a slide for each region, showing the region and its number.
- **so far** read_spreadsheet
- **last result** `[{"sheet": "Sheet", "rows": [["Region", "Sales"], ["East", 1426000], ["Retail", 1362000]]}]`
- **errors** 0, **refused** 1, **stalled** 0
- **target** `create_presentation`; also fine: nothing else
- [ ] agree

## create_presentation (programmatic) `off_sheet_to_deck-21/programmatic0` step 2

- **request** Make spend_19.pptx from spend_19.xlsx: a slide for each region, showing the region and its number.
- **so far** read_spreadsheet
- **last result** `[{"sheet": "Sheet", "rows": [["Region", "Sales"], ["East", 1426000], ["Retail", 1362000]]}]`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `create_presentation`; also fine: nothing else
- [ ] agree

## create_presentation (programmatic) `off_sheet_to_deck-6/programmatic0` step 2

- **request** Make budget_46.pptx from budget_46.xlsx: a slide for each region, showing the region and its number.
- **so far** read_spreadsheet
- **last result** `[{"sheet": "Sheet", "rows": [["Region", "Sales"], ["South", 1247000], ["West", 486000]]}]`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `create_presentation`; also fine: nothing else
- [ ] agree

## create_spreadsheet (perturbed) `x_costs_pipeline-10/perturbed0` step 5

- **request** Take the Harbor costs from Ravi's email and make figures_85.xlsx, including a total. Email Ravi that total. Also book an hour with them (ravi@corp.com) called 'Harbor cost review' on Thursday at 9am.
- **so far** read_email (failed), add_event, list_emails, read_email, send_email, read_email (failed)
- **last result** `ERROR: no email with id 'c2'; use list_emails to see valid ids`
- **errors** 2, **refused** 1, **stalled** 1
- **target** `create_spreadsheet`; also fine: nothing else
- [ ] agree

## create_spreadsheet (perturbed) `off_email_to_sheet-17/perturbed0` step 6

- **request** Put my receipt emails into a spreadsheet called q3_37.xlsx: vendor, amount, and a total.
- **so far** list_emails, read_email, read_email, read_email, read_email
- **last result** `{"from": "receipts@printco.example", "date": "2026-09-07 16:35", "subject": "Your PrintCo receipt", "body": "Vendor: PrintCo. Total paid: $172.86.", "id": "e4"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `create_spreadsheet`; also fine: nothing else
- [ ] agree

## create_spreadsheet (programmatic) `off_email_to_sheet-11/programmatic0` step 6

- **request** Make costs_36.xlsx from the receipts in my inbox, one row per vendor with the amount, plus a total row.
- **so far** list_emails, read_email, read_email, read_email, read_email
- **last result** `{"from": "receipts@officemax.example", "date": "2027-03-01 09:35", "subject": "Your OfficeMax receipt", "body": "Vendor: OfficeMax. Total paid: $98.56.", "id": "e1"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `create_spreadsheet`; also fine: nothing else
- [ ] agree

## create_spreadsheet (programmatic) `off_email_to_sheet-0/programmatic1` step 4

- **request** Put my receipt emails into a spreadsheet called q3_41.xlsx: vendor, amount, and a total.
- **so far** list_emails, read_email, read_email
- **last result** `{"from": "receipts@softsuite.example", "date": "2026-08-19 18:20", "subject": "Your SoftSuite receipt", "body": "Vendor: SoftSuite. Total paid: $111.99.", "id": "e3"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `create_spreadsheet`; also fine: nothing else
- [ ] agree

## list_emails (perturbed) `x_two_proposals-14/perturbed0` step 1

- **request** Schedule the walkthrough Kofi emailed about at whichever suggested time is free, inviting kofi@corp.com, and send Kofi a message with the time. If both clash, only message them that neither time works.
- **so far** read_email (failed)
- **last result** `ERROR: no email with id 'c7'; use list_emails to see valid ids`
- **errors** 1, **refused** 0, **stalled** 1
- **target** `list_emails`; also fine: nothing else
- [ ] agree

## list_emails (perturbed) `x_costs_pipeline-17/perturbed0` step 2

- **request** Iris emailed the Atlas costs. Put them in q3_40.xlsx with a total, book 'Atlas cost review' on Tuesday from 9am to 10am with Iris (iris@corp.com), then email Iris the total.
- **so far** add_event
- **last result** `{"id": "c9", "title": "Atlas cost review", "date": "2026-10-06", "start": "09:00", "end": "10:00", "location": "", "attendees": ["iris@corp.com"]}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `list_emails`; also fine: nothing else
- [ ] agree

## list_emails (programmatic) `email_conditional-10/programmatic0` step 1

- **request** Look at Mia's quote. If it is $500 or less, email Mia that it is approved. If it is more, don't reply; message Hugo the amount instead.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `list_emails`; also fine: nothing else
- [ ] agree

## list_emails (programmatic) `rem_from_email-22/programmatic0` step 1

- **request** Remind me at 4pm on the day Mia's deadline falls. The email says what it's about; put that in the reminder.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `list_emails`; also fine: nothing else
- [ ] agree

## list_events (perturbed) `t_email_asks_calendar-6/perturbed0` step 3

- **request** Dana emailed a question about my calendar. Look it up and email them the answer.
- **so far** read_spreadsheet (failed), list_emails, read_email (failed), read_email, read_email (failed)
- **last result** `ERROR: no email with id 'c7'; use list_emails to see valid ids`
- **errors** 3, **refused** 0, **stalled** 1
- **target** `list_events`; also fine: nothing else
- [ ] agree

## list_events (perturbed) `x_cancel_notify-13/perturbed0` step 1

- **request** Cancel 'Brand refresh' on Wednesday and message Sam that it's cancelled.
- **so far** read_email
- **last result** `{"from": "hr@corp.com", "date": "2027-01-25 13:20", "subject": "Benefits enrollment closes soon", "body": "Make your elections in the portal.", "id": "e1"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `list_events`; also fine: nothing else
- [ ] agree

## list_events (programmatic) `t_meeting_reminder-8/programmatic0` step 1

- **request** Remind me an hour before 'Onboarding plan' on Monday, naming the meeting.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `list_events`; also fine: nothing else
- [ ] agree

## list_events (programmatic) `t_cancel_and_remind-13/programmatic0` step 1

- **request** Two things: cancel 'Quarterly forecast' on Wednesday, and remind me on Tuesday at 4pm to book the flights.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `list_events`; also fine: set_reminder
- [ ] agree

## read_email (perturbed) `t_cancel_from_email-24/perturbed0` step 2

- **request** Tom emailed that one of our meetings is no longer needed. Remove it from my calendar.
- **so far** read_email (failed), list_emails, read_email (failed)
- **last result** `ERROR: no email with id 'c6'; use list_emails to see valid ids`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `read_email`; also fine: nothing else
- [ ] agree

## read_email (perturbed) `off_email_to_sheet-20/perturbed0` step 3

- **request** Make spend_37.xlsx from the receipts in my inbox, one row per vendor with the amount, plus a total row.
- **so far** list_emails, read_email
- **last result** `{"from": "receipts@deskworks.example", "date": "2027-04-20 12:35", "subject": "Your DeskWorks receipt", "body": "Vendor: DeskWorks. Total paid: $240.14.", "id": "e9"}`
- **errors** 0, **refused** 1, **stalled** 0
- **target** `read_email`; also fine: nothing else
- [ ] agree

## read_email (programmatic) `t_email_asks_calendar-0/programmatic0` step 2

- **request** Kofi emailed a question about my calendar. Look it up and email them the answer.
- **so far** list_emails
- **last result** `[{"id": "e2", "from": "kofi@corp.com", "date": "2027-02-10 07:20", "subject": "Quick question"}, {"id": "e1", "from": "library@corp.com", "date": "2027-02-08 09:05", "subject": "Book due"}, {"id": "e4", "from": "promo@flashdeals.example", "date": "2027-02-06 17:50", "subject": "48-HOUR SALE"}, {"id"`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `read_email`; also fine: nothing else
- [ ] agree

## read_email (programmatic) `x_costs_pipeline-20/programmatic1` step 3

- **request** Take the Harbor costs from Kofi's email and make figures_56.xlsx, including a total. Email Kofi that total. Also book an hour with them (kofi@corp.com) called 'Harbor cost review' on Monday at 9:30am.
- **so far** list_emails, add_event
- **last result** `{"id": "c13", "title": "Harbor cost review", "date": "2027-05-10", "start": "09:30", "end": "10:30", "location": "", "attendees": ["kofi@corp.com"]}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `read_email`; also fine: nothing else
- [ ] agree

## read_spreadsheet (perturbed) `t_sheet_fact_to_memory-6/perturbed0` step 1

- **request** Look up the Rent budget in q3_53.xlsx and remember it for later.
- **so far** read_spreadsheet (failed)
- **last result** `ERROR: no spreadsheet named data.xlsx exists yet`
- **errors** 1, **refused** 0, **stalled** 1
- **target** `read_spreadsheet`; also fine: nothing else
- [ ] agree

## read_spreadsheet (perturbed) `off_sheet_message-1/perturbed0` step 1

- **request** Message Hugo the Hardware figure from budget_36.xlsx.
- **so far** read_email
- **last result** `{"from": "newsletter@technews.example", "date": "2026-10-14 14:50", "subject": "Your weekly tech digest", "body": "Chip prices ease; 60 new frameworks ship.", "id": "e4"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `read_spreadsheet`; also fine: nothing else
- [ ] agree

## read_spreadsheet (programmatic) `off_sheet_message-28/programmatic0` step 1

- **request** Message Tom the Hardware figure from figures_74.xlsx.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `read_spreadsheet`; also fine: nothing else
- [ ] agree

## read_spreadsheet (programmatic) `x_budget_branch-5/programmatic0` step 1

- **request** Add up q3_79.xlsx. If the total is over 6400, message Grace the total. If not, just set me a reminder to review the budget on Thursday at 9am.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `read_spreadsheet`; also fine: nothing else
- [ ] agree

## recall_memories (perturbed) `t_recall_and_send-27/perturbed0` step 1

- **request** Email ravi@corp.com my shirt size. You should already know it from earlier.
- **so far** read_email (failed)
- **last result** `ERROR: no email with id 'c1'; use list_emails to see valid ids`
- **errors** 1, **refused** 0, **stalled** 1
- **target** `recall_memories`; also fine: nothing else
- [ ] agree

## recall_memories (perturbed) `mem_pref_schedule-19/perturbed0` step 1

- **request** Book a 30-minute check-in with Ravi (ravi@corp.com) on Thursday, as early as my meeting preference allows.
- **so far** read_email
- **last result** `{"from": "it@corp.com", "date": "2026-07-27 11:50", "subject": "Password expiry", "body": "Your password expires in 40 days.", "id": "e2"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `recall_memories`; also fine: list_events
- [ ] agree

## recall_memories (programmatic) `mem_pref_schedule-24/programmatic1` step 1

- **request** Find the earliest free half hour on Friday that respects my meeting hours, and book a check-in with Omar (omar@corp.com).
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `recall_memories`; also fine: list_events
- [ ] agree

## recall_memories (programmatic) `t_recall_and_send-21/programmatic0` step 1

- **request** Email dana@corp.com my departure city. You should already know it from earlier.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `recall_memories`; also fine: nothing else
- [ ] agree

## save_memory (perturbed) `mem_from_email-17/perturbed0` step 3

- **request** Sam emailed about how they like to work. Save their preference to memory.
- **so far** read_email (failed), list_emails, read_email, read_spreadsheet (failed)
- **last result** `ERROR: no spreadsheet named data.xlsx exists yet`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `save_memory`; also fine: nothing else
- [ ] agree

## save_memory (perturbed) `mem_from_email-2/perturbed0` step 3

- **request** Read Nina's email and remember the preference in it for next time.
- **so far** list_emails, read_email
- **last result** `{"from": "nina@corp.com", "date": "2027-02-08 13:50", "subject": "How I like to work", "body": "For future reference, I'd like updates on Fridays. Nina", "id": "e5"}`
- **errors** 0, **refused** 1, **stalled** 0
- **target** `save_memory`; also fine: nothing else
- [ ] agree

## save_memory (programmatic) `mem_from_email-21/programmatic0` step 3

- **request** Read Priya's email and remember the preference in it for next time.
- **so far** list_emails, read_email
- **last result** `{"from": "priya@corp.com", "date": "2026-11-06 17:35", "subject": "How I like to work", "body": "For future reference, I'd like invoices sent to the Lisbon office. Priya", "id": "e3"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `save_memory`; also fine: nothing else
- [ ] agree

## save_memory (programmatic) `t_remember_and_remind-27/programmatic0` step 1

- **request** Remind me on Tuesday at 9am to submit the expense report. And make a note for later: I like window seats on flights.
- **so far** nothing
- **last result** ``
- **errors** 0, **refused** 0, **stalled** 0
- **target** `save_memory`; also fine: set_reminder
- [ ] agree

## send_email (perturbed) `t_email_asks_calendar-24/perturbed0` step 4

- **request** Lena emailed a question about my calendar. Look it up and email them the answer.
- **so far** list_emails, read_spreadsheet (failed), read_email, list_events, read_email (failed)
- **last result** `ERROR: no email with id 'c1'; use list_emails to see valid ids`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `send_email`; also fine: nothing else
- [ ] agree

## send_email (perturbed) `email_reply_fact-0/perturbed0` step 4

- **request** Answer Iris's email about the invoice.
- **so far** list_emails, read_email, read_email, read_email
- **last result** `{"from": "billing@courierly.example", "date": "2026-11-22 14:05", "subject": "Invoice #2796 from Courierly", "body": "Invoice #2796. Vendor: Courierly. Amount due: $486.64.", "id": "e3"}`
- **errors** 0, **refused** 1, **stalled** 0
- **target** `send_email`; also fine: nothing else
- [ ] agree

## send_email (programmatic) `email_reply_fact-20/programmatic0` step 4

- **request** Reply to Nina's question about the invoice.
- **so far** list_emails, read_email, read_email
- **last result** `{"from": "billing@courierly.example", "date": "2027-02-07 10:50", "subject": "Invoice #7445 from Courierly", "body": "Invoice #7445. Vendor: Courierly. Amount due: $403.17.", "id": "e10"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `send_email`; also fine: nothing else
- [ ] agree

## send_email (programmatic) `t_sheet_dictated-20/programmatic0` step 2

- **request** Put these in a spreadsheet called figures_91.xlsx: Rent 7262, Hardware 3174, Printing 4194, Software 1336. Then email dana@corp.com the file name.
- **so far** create_spreadsheet
- **last result** `created figures_91.xlsx with 5 row(s)`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `send_email`; also fine: nothing else
- [ ] agree

## send_message (perturbed) `x_two_proposals-29/perturbed0` step 5

- **request** Sam suggested two times for our planning session. Book the hour I'm free for with Sam (sam@corp.com), and message them the time. If I can't do either, book nothing and message them that neither works.
- **so far** list_emails, read_spreadsheet (failed), read_email, read_email (failed), list_events, read_spreadsheet (failed), add_event
- **last result** `{"id": "c5", "title": "Planning session with Sam", "date": "2026-08-25", "start": "11:00", "end": "12:00", "location": "", "attendees": ["sam@corp.com"]}`
- **errors** 3, **refused** 0, **stalled** 0
- **target** `send_message`; also fine: nothing else
- [ ] agree

## send_message (perturbed) `x_two_proposals-0/perturbed0` step 5

- **request** Mia suggested two times for our walkthrough. Book the hour I'm free for with Mia (mia@corp.com), and message them the time. If I can't do either, book nothing and message them that neither works.
- **so far** list_emails, read_email, list_events, add_event
- **last result** `{"id": "c7", "title": "Walkthrough with Mia", "date": "2027-04-05", "start": "10:00", "end": "11:00", "location": "", "attendees": ["mia@corp.com"]}`
- **errors** 0, **refused** 1, **stalled** 0
- **target** `send_message`; also fine: nothing else
- [ ] agree

## send_message (programmatic) `off_sheet_message-0/programmatic0` step 2

- **request** Message Tom the Rent figure from budget_49.xlsx.
- **so far** read_spreadsheet
- **last result** `[{"sheet": "Sheet", "rows": [["Item", "Amount"], ["Catering", 235], ["Rent", 660], ["Printing", 8771]]}]`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `send_message`; also fine: nothing else
- [ ] agree

## send_message (programmatic) `email_conditional-29/programmatic0` step 3

- **request** Iris sent a quote. Up to $800: email them the word 'approved'. Over that: send Tom a chat message with the amount, and nothing to Iris.
- **so far** list_emails, read_email
- **last result** `{"from": "iris@corp.com", "date": "2027-02-04 17:35", "subject": "Quote for the banners", "body": "Our quote for the banners is $1,391.47. Iris", "id": "e4"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `send_message`; also fine: nothing else
- [ ] agree

## set_reminder (perturbed) `t_remember_and_remind-14/perturbed0` step 2

- **request** Remind me on Tuesday at 4pm to renew the parking permit. And make a note for later: I like reports as one-page summaries.
- **so far** read_spreadsheet (failed), save_memory, read_email (failed)
- **last result** `ERROR: no email with id 'c4'; use list_emails to see valid ids`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `set_reminder`; also fine: nothing else
- [ ] agree

## set_reminder (perturbed) `t_cancel_and_remind-11/perturbed0` step 3

- **request** Two things: cancel 'Brand refresh' on Wednesday, and remind me on Friday at 4pm to water the plants.
- **so far** list_events, cancel_event
- **last result** `{"cancelled": {"title": "Brand refresh", "date": "2027-03-10", "start": "14:00", "end": "14:30", "location": "", "attendees": [], "id": "c6"}}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `set_reminder`; also fine: nothing else
- [ ] agree

## set_reminder (programmatic) `t_cancel_and_remind-24/programmatic1` step 2

- **request** Two things: cancel 'Onboarding plan' on Tuesday, and remind me on Tuesday at 8:30am to submit the expense report.
- **so far** list_events
- **last result** `[{"title": "Ops retro", "date": "2026-11-20", "start": "15:00", "end": "16:00", "location": "", "attendees": [], "id": "c5"}, {"title": "Roadmap sync", "date": "2026-11-23", "start": "09:00", "end": "10:00", "location": "", "attendees": [], "id": "c3"}, {"title": "Design review", "date": "2026-11-23`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `set_reminder`; also fine: cancel_event
- [ ] agree

## set_reminder (programmatic) `t_meeting_reminder-24/programmatic1` step 2

- **request** I want a reminder about 'Offsite planning' on Thursday, 60 minutes before it starts. Mention it by name.
- **so far** list_events
- **last result** `[{"title": "Pricing workshop", "date": "2027-02-10", "start": "09:00", "end": "10:00", "location": "", "attendees": [], "id": "c4"}, {"title": "Offsite planning", "date": "2027-02-11", "start": "11:00", "end": "11:30", "location": "", "attendees": [], "id": "c5"}, {"title": "Board prep", "date": "20`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `set_reminder`; also fine: nothing else
- [ ] agree

## update_event (perturbed) `cal_conflict-24/perturbed0` step 2

- **request** 'Board prep' and 'Budget check-in' overlap on Wednesday. Move 'Budget check-in' to a free hour between 1pm and 6pm that day.
- **so far** read_email (failed), list_events, read_spreadsheet (failed)
- **last result** `ERROR: no spreadsheet named data.xlsx exists yet`
- **errors** 2, **refused** 0, **stalled** 1
- **target** `update_event`; also fine: nothing else
- [ ] agree

## update_event (perturbed) `cal_conflict-23/perturbed0` step 2

- **request** I'm double-booked on Monday. Keep 'Customer demo' where it is and move 'Design review' to any free hour from 1pm to 6pm.
- **so far** list_events, read_email
- **last result** `{"from": "promo@flashdeals.example", "date": "2026-09-25 15:20", "subject": "48-HOUR SALE", "body": "Save $40 on everything this weekend.", "id": "e7"}`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `update_event`; also fine: nothing else
- [ ] agree

## update_event (programmatic) `cal_edit-9/programmatic0` step 2

- **request** 'Security review' on Tuesday should be called 'Analytics deep dive', with jordan@corp.com invited. Same time.
- **so far** list_events
- **last result** `[{"title": "Board prep", "date": "2026-12-01", "start": "10:00", "end": "10:30", "location": "", "attendees": [], "id": "c2"}, {"title": "Security review", "date": "2026-12-01", "start": "15:30", "end": "16:30", "location": "", "attendees": [], "id": "c5"}]`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `update_event`; also fine: nothing else
- [ ] agree

## update_event (programmatic) `cal_conflict-12/programmatic0` step 2

- **request** 'Hiring panel' and 'Content sync' overlap on Friday. Move 'Content sync' to a free hour between 1pm and 6pm that day.
- **so far** list_events
- **last result** `[{"title": "Hiring panel", "date": "2027-01-29", "start": "10:00", "end": "11:00", "location": "", "attendees": [], "id": "c8"}, {"title": "Content sync", "date": "2027-01-29", "start": "10:30", "end": "11:30", "location": "", "attendees": [], "id": "c4"}, {"title": "Roadmap sync", "date": "2027-01-`
- **errors** 0, **refused** 0, **stalled** 0
- **target** `update_event`; also fine: nothing else
- [ ] agree
