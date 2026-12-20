from what i understand from temporal it has:
    activities: a normal function or method that executes a single, well-defined action short long running, handles mostly I/O
    workflows: runs activities, decide what runs, in what order, and what to do on failure.
    workers: they run both workflows and activities. They poll the server for work on a task queue.
    run workflow: client does this. It connects to the Temporal server and starts a workflow by name and ID.


how they fit together:
    workflow = the recipe, activities = the steps. one workflow can call many activities
    workflow is a class with one @workflow.run method (the entry point). can also have @workflow.signal (receive msgs like approve/reject) and @workflow.query (read its state)
    workflow decides everything: which activities run, order, parallel or not, which failures matter, what to undo, when to wait
    client doesnt pick activities, it only sends the input data (the payment event)
    activities just do one job and say if it worked or failed


workflow shapes (i choose):
    just 1 activity is fine (process file), still gets retries + crash recovery
    in order when steps depend on each other: pay -> update order -> send confirmation -> ship (no shipping if not paid)
    in parallel when independent: send email + send sms at same time (asyncio.gather)
    or a mix of both


not every step has to succeed:
    charge fails -> stop everything
    update order fails -> refund (saga)
    receipt fails -> just log it, dont refund someone cause an email failed

need a 2nd workflow only for a different process (like monthly subscription), more steps = more activities in same workflow


my project flow:
    api gets webhook -> client.start_workflow(PaymentWorkflow.run, event) -> worker picks it up -> workflow runs the activities
    use start_workflow not execute_workflow: start returns right away so api can reply 200 fast, execute waits till done (approval could take days or years..)
