"""nustd.pool.pools - the pools nustd ships, each one module over the ``nustd.pool`` protocol.

- ``mp``: processes on this machine
- ``cluster``: Ray actors (and ``RayCluster``, the Ray connection they run inside)
- ``threads``: threads in this process
- ``tasks``: asyncio tasks in this process

Every pool module exports the same names, so code reads the same whichever
pool it uses: the preset ``pool(...)``, the facade ``Pool``, its fabric and
ref (``ProcessPool`` / ``ProcessPoolRef``, ``ActorPool`` /
``ActorPoolRef``, ``ThreadPool`` / ``ThreadPoolRef``, ``TaskPool`` /
``TaskPoolRef``), the ops (``dispatch``, ``teleport``, ``launch``,
``carriers``, ``revoke``, ``interrupt``, ``cancel``, ``stop``, ``kill``,
``status``, ``wait``) and the atoms (``Dispatch``, ``Teleport``,
``Launch``, ``Carriers``, ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``,
``Kill``, ``Status``, ``Wait``).

Nothing is imported here: each pool loads on its own import, so ``mp``
never pulls Ray in.
"""
