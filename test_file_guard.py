from core.agent import FILE_CHANGE, run_agent

blocked = ['Append the line "shipped" to a file called journal.txt', "Delete test.txt"]
allowed = ["Write a short poem on AI", "Convert to Morse code: sos", "Count the vowels in: hello world"]

print("blocked:", all(FILE_CHANGE.search(t) for t in blocked))
print("allowed:", not any(FILE_CHANGE.search(t) for t in allowed))
print(run_agent(blocked[0], None))