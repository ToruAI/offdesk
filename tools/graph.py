import os

import relate

memory = relate.connect(":memory:")
print(memory.execute("RETURN 'hello' AS greeting").single()["greeting"])
memory.close()

conn = relate.connect("./team.rl")
conn.close()
print(os.path.exists("team.rl"))
