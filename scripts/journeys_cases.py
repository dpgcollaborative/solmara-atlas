"""Facilitator-authored continuations. No step changes an Atlas record."""


def step(office, title, reason, evidence, notice, choices=None, *, xsl=0, packs=0):
    return dict(
        office=office,
        title=title,
        reason=reason,
        evidence=evidence,
        notice=notice,
        next=choices or {},
        xsl=xsl,
        packs=packs,
    )


def nela():
    welfare = "Marindi Social Welfare · SW-001"
    ministry = "Ministry of Social Protection"
    bank = "Marindi Community Bank · BK-001"
    return dict(
        name="Nela Corgan",
        service="Child support",
        household="HH-0000001",
        title="A birth is registered. Can support begin?",
        history=[
            ("Antenatal visit", "E-008"),
            ("One birth, two records", "E-012", "E-159"),
            ("Orlan registers Nela", "E-013"),
            ("Elvessa applies for support", "E-014"),
            ("Six-week visit", "E-165"),
        ],
        boundary="The grant is pending. The clinic records follow-up care independently. Both birth entries name Elvessa (P-001), Nela’s mother.",
        date="2026-05-01",
        reference="DEMO-CHILD-NELA-MAY",
        assumption="Consider one May instalment for Nela. Choose a social registry response. If approved, assume the payee has a verified account at Marindi Community Bank (BK-001).",
        context="January predates Nela’s birth. Keep the four original residents and their budget unchanged. A budget balance cannot establish a registry threshold.",
        discuss="What should the clinic know about this application? What evidence would change the benefit decision?",
        steps={
            "start": step(
                welfare,
                "Does the household meet the threshold?",
                "The birth is registered and Nela is under five. The Ministry must also confirm that the household is below the social registry threshold.",
                "Registration confirmation, child’s age and a current threshold result. Clinical notes stay at the clinic.",
                "Your application is open. We will check the household record and tell you the decision.",
                {
                    "confirm": "Below the threshold",
                    "missing": "Record missing",
                    "refuse": "At or above the threshold",
                },
            ),
            "missing": step(
                welfare,
                "Request a correction",
                "A missing assessment leaves eligibility open. Lisvena takes a correction request at the counter and keeps the original application.",
                "Application receipt and the disputed household entry. Ask the registry to return an updated result.",
                "Bring your receipt to SW-001. You can correct the household record without starting again.",
                {
                    "confirm": "Corrected result is below",
                    "refuse": "Threshold still unmet",
                    "pending": "Still waiting",
                },
            ),
            "pending": step(
                welfare,
                "Awaiting the registry",
                "Lisvena retains the open case for follow-up. There is no payment instruction.",
                "Outstanding request and contact preference.",
                "Use the same receipt at SW-001 to check progress. We still need the assessment.",
            ),
            "refuse": step(
                ministry,
                "Explain the refusal",
                "The returned result fails the threshold test. The registration remains valid and care continues.",
                "Decision reference, failed criterion and review route. Keep the household file with Social Protection.",
                "We refused May support because the household did not fall below the threshold. Ask SW-001 to review an error.",
                {
                    "correct": "Review corrects the result",
                    "uphold": "Review confirms refusal",
                },
            ),
            "uphold": step(
                ministry,
                "Review confirms the decision",
                "A second officer checks the disputed entry. The current assessment still falls outside the qualifying range.",
                "Review reference, decision and reason.",
                "We checked the entry and upheld the May decision. SW-001 can explain the record we used.",
            ),
            "correct": step(
                ministry,
                "Reverse the refusal",
                "The registry corrects the disputed entry. A reviewer confirms a below-threshold result for May and replaces the refusal.",
                "Corrected result and review reference linked to the existing application.",
                "We corrected the decision. Nela qualifies for the May grant. Payment is still due.",
                {"authorize": "Send the corrected award"},
            ),
            "confirm": step(
                ministry,
                "Approve one May instalment",
                "The household meets both tests. Social Protection awards XSL 600 for May. Finance still has to authorise the payment.",
                "Award reference, period, amount and payee reference for Finance.",
                "Nela qualifies for XSL 600 for May. We will confirm when the money arrives.",
                {"authorize": "Send the award to Finance"},
            ),
            "authorize": step(
                "Ministry of Finance · Treasury",
                "Authorise the instruction",
                "Finance checks for an existing May instruction and authorises one XSL 600 credit against the award.",
                "One payment reference, XSL 600 and a verified account reference for the bank.",
                "Finance has authorised the payment. Wait for confirmation before travelling to the bank.",
                {"credited": "Bank confirms credit", "trace": "Confirmation missing"},
            ),
            "trace": step(
                bank,
                "Trace the first instruction",
                "An acknowledgement is missing. Finance asks the bank to look up the original reference before taking further action.",
                "Original payment reference and posting status only.",
                "The bank is checking the payment. Keep your reference. You do not need to reapply.",
                {
                    "credited": "Find the original credit",
                    "unsettled": "Bank cannot confirm",
                },
            ),
            "unsettled": step(
                "Ministry of Finance · Treasury",
                "Credit remains unconfirmed",
                "Finance keeps the original instruction under reconciliation. No second payment is sent.",
                "Open trace and original reference.",
                "Your grant stands. Ask SW-001 for the outcome of the bank check.",
            ),
            "credited": step(
                bank,
                "One credit confirmed",
                "The bank confirms a single May posting. Finance closes the instruction. Withdrawal is a separate choice.",
                "Payment reference, posted amount and confirmation for Finance.",
                "Your XSL 600 May payment has reached the account. You can leave it there or withdraw it.",
                xsl=600,
            ),
        },
    )


def halvi(trips):
    early, late, cancelled = (trips[key] for key in ("early", "late", "cancelled"))
    if not (
        early["fits"]
        and early["home"]
        and early["status"] == "unknown"
        and late["window"] == "outside_session"
        and late["home"] is None
        and cancelled["status"] == "disconnected"
    ):
        raise ValueError(
            "The R1 journey options have changed. Review the Pyr exercise."
        )
    bank = "Carrowen Harbour bank · BK-006"
    helpdesk = "Social Protection · pension desk"
    counter = {"collected": "Bank verifies and pays", "hold": "Counter cannot verify"}
    return dict(
        name="Halvi Tellen",
        service="Island pension",
        household="HH-0000003",
        title="Can Halvi collect her pension?",
        history=[
            ("Outreach delayed by rough seas", "E-009"),
            ("Application taken offline", "E-010"),
            ("Submitted at Carrowen Harbour", "E-011"),
        ],
        boundary="The ID team submitted the card request. Its decision is unknown. Halvi already collected a January pension. These are separate services.",
        date="2026-03-03",
        reference="DEMO-PENSION-HALVI-MAR",
        assumption="An existing March pension is due. Use a dry Tuesday and a 30-minute bank visit. R1 estimates times. Boarding and counter verification are separate assumptions.",
        context="January includes a pension of XSL 1,600, a family transfer of XSL 1,800 and XSL 360 for return fares. With no sailing for the entire month, neither payment arrives and both fares are saved. The March exercise tests a single crossing.",
        comparisons={
            "transfer_delayed": "Family transfer delayed",
            "ferry_cancelled": "No sailings all month",
        },
        discuss="Who can help without a phone or a new card? What would prove that the pension was collected?",
        steps={
            "start": step(
                helpdesk,
                "Plan a visit from Pyr Village",
                "Halvi checks dates at the nursing station. Her home has no mobile coverage or street number. She can use written directions and take a paper reference to the harbour bank.",
                "Pension reference and counter hours. The ID team keeps the offline application.",
                "Keep your card receipt. Ask at the nursing station about the next sailing and bank hours.",
                {
                    "early": "Leave at 05:30",
                    "late": "Leave at 10:00",
                    "cancelled": "Close ferry FR-02",
                },
            ),
            "early": step(
                bank,
                "A visit fits before the return",
                f"Assume Halvi boards. R1 puts her at the bank at {early['arrival']} and back home at {early['home']}. The counter checks the recipient and unpaid March entry.",
                "Approved recipient check, month and unpaid reference. No card issuance is assumed.",
                "Show your pension reference at the counter. The clerk will check it before handing over cash.",
                counter,
            ),
            "late": step(
                "Pyr outreach liaison",
                "The counter will be closed",
                f"R1 gives an arrival of {late['arrival']}, outside the service window, with no same-day return. Halvi checks before leaving and defers the trip.",
                "Departure time and service window. Leave March marked unpaid.",
                "The late sailing misses the counter. Ask the liaison for an early crossing next Tuesday.",
                {"rebook": "Try next Tuesday", "waiting": "No new crossing yet"},
            ),
            "cancelled": step(
                "Pyr outreach liaison",
                "The crossing is unavailable",
                "Closing FR-02 disconnects the route to the bank. The liaison offers a new trip without opening another pension claim.",
                "Closure notice and next sailing. No payment details go to the ferry operator.",
                "The ferry is cancelled. Keep your reference and check the next visit in person.",
                {
                    "rebook": "Restore FR-02 and rebook",
                    "waiting": "No new crossing yet",
                },
            ),
            "waiting": step(
                helpdesk,
                "Collection deferred",
                "The pension desk keeps the existing March entry outstanding and offers a paper follow-up through the liaison.",
                "Unpaid period and preferred follow-up point.",
                "The March pension remains available. Ask the liaison for the next date.",
            ),
            "rebook": step(
                bank,
                "Try the early sailing again",
                f"Assume a dry Tuesday, a 05:30 start and a seat. The bank visit fits from {early['arrival']}, with a return home at {early['home']}. Check the original March entry.",
                "Recipient check and original unpaid reference.",
                "Take your March reference to the counter. You do not need another pension application.",
                counter,
            ),
            "hold": step(
                bank,
                "Pause the payout",
                "The counter cannot verify the recipient. It gives Halvi a paper referral to Social Protection and keeps the payment on hold.",
                "Payout reference and reason for referral. Social Protection can return a verification result.",
                "We have held the money for you. Show this paper to the pension desk for a review.",
                {
                    "review": "Desk confirms the recipient",
                    "unresolved": "Still unverified",
                },
            ),
            "review": step(
                helpdesk,
                "Clear the hold",
                "Assume a desk review confirms Halvi under the bank’s accepted procedure. At the next feasible visit, the clerk rechecks that March is unpaid.",
                "Review result, outstanding month and existing reference.",
                "The desk has confirmed your details. Return with this paper on an early sailing.",
                {"collected": "Bank verifies and pays"},
            ),
            "unresolved": step(
                helpdesk,
                "Keep the referral open",
                "Verification remains outstanding. The pension stays due. The identity agency still owns the separate card request.",
                "Open referral and safe contact point.",
                "Keep this receipt for the next outreach visit. No cash has been handed over.",
            ),
            "collected": step(
                bank,
                "One pension collected",
                "The clerk verifies Halvi, checks March is still unpaid and hands over XSL 1,600 once. The pension desk receives a collection receipt.",
                "Original payout reference and paid status for March.",
                "You received XSL 1,600 for March. Keep this paper receipt. The ID team will handle your card separately.",
                xsl=1600,
            ),
        },
    )


def orra():
    desk = "Lydessa district relief desk"
    team = "Osnor field team"
    depot = "Cooperative · AG-001"
    return dict(
        name="Orra Salvane",
        service="Farm recovery",
        household="HH-0000002",
        title="Who can collect seed after a drought?",
        history=[
            ("Orra delivers beans", "E-015"),
            ("Cooperative sends the beans", "E-048"),
            ("Marindi Santos buys from Elvessa", "E-016"),
            ("The buyer asks about banking", "E-017"),
        ],
        boundary="The buyer’s bank enquiry belongs to Marindi Santos (P-012). The consignment proves a delivery. It establishes neither land ownership nor drought loss.",
        date="2026-05-11",
        reference="DEMO-SEED-OSNOR-MAY",
        assumption="Separate Osnor exercise. Assume a drought declaration, one seed pack per verified affected holding and a temporary pickup at AG-001. Orra has no assigned emergency cohort.",
        context="The January household budget already counts Nyra’s XSL 600 grant paid to Orra. The comparisons each delay one receipt. No seed, relief cash or April sales are added.",
        comparisons={
            "farm_late": "A quarter of farm receipts delayed",
            "grant_late": "Nyra’s grant is late",
        },
        discuss="How can a grower who shares a plot demonstrate loss? How can the cooperative prevent a second issue to the same holding?",
        steps={
            "start": step(
                desk,
                "Check cultivation and loss",
                "Orra and Aurin share the farm. A disaster declaration covers the area. The desk needs evidence that they cultivate the affected holding and suffered a loss.",
                "Declaration area, holding reference and field confirmation. A delivery receipt can help locate the grower.",
                "Bring your receipt to the district desk. If the plot record is wrong, ask for a field visit.",
                {
                    "verify": "Field check confirms both",
                    "dispute": "Plot record disputed",
                },
            ),
            "dispute": step(
                team,
                "Hear the grower’s account",
                "The plot record names a different grower. An officer visits with the cooperative, records the shared cultivation claim and checks the crop loss.",
                "Holding reference, field finding and a correction request. Keep Nyra’s grant outside the claim.",
                "Show the officer which plot you farm. A signed field check can support your correction.",
                {
                    "revisit": "Review verifies the claim",
                    "decline": "Loss remains unverified",
                },
            ),
            "decline": step(
                desk,
                "Give reasons for refusal",
                "The review cannot establish a loss on this holding. No voucher is issued. The family can submit a corrected field report.",
                "Claim reference and reason for refusal.",
                "We could not verify the crop loss. Bring a corrected field report to the district desk for reconsideration.",
            ),
            "revisit": step(
                desk,
                "Accept the field correction",
                "A reviewer accepts the signed visit report for this claim. Orra and Aurin cultivate one affected holding. No land record is rewritten.",
                "One verified holding reference, collector and unused allocation.",
                "The review accepted your correction. Your farm qualifies for one seed pack.",
                {"issued": "Reserve one pack"},
            ),
            "verify": step(
                desk,
                "Approve one holding",
                "The team verifies cultivation and loss. The district checks for an earlier allocation to either grower on the same holding.",
                "One verified holding reference, collector and unused allocation.",
                "Your farm qualifies for one pack. We will tell you when it is reserved.",
                {"issued": "Reserve one pack"},
            ),
            "issued": step(
                depot,
                "Reserve seed at Osnor",
                "The cooperative reserves one pack against a single-use paper voucher. The district records the reservation separately from collection.",
                "Voucher reference, authorised collector, pickup point and end of collection window.",
                "Take the voucher to Osnor Collection Point by 29 May. Ask the district desk for help if you cannot get there.",
                {
                    "redeemed": "Orra presents the voucher",
                    "expired": "Pickup window closes",
                },
            ),
            "expired": step(
                desk,
                "Return unclaimed stock",
                "The cooperative releases the reserved pack after 29 May. The desk can review access problems before any new allocation.",
                "Expired voucher and stock release. Keep collection unconfirmed.",
                "The pickup window closed. Ask the district desk to review why you could not collect.",
            ),
            "redeemed": step(
                depot,
                "One seed pack collected",
                "The cooperative checks the collector and unused voucher, hands over one pack and cancels the paper token. A duplicate request would find the spent reference.",
                "Voucher reference and collection receipt for the district.",
                "You collected one seed pack for your farm. Keep the receipt. Your child grant is unchanged.",
                packs=1,
            ),
        },
    )
