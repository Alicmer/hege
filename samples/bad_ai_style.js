import fs from "fs";
import unusedHelper from "left-pad";

// TODO: implement later
export function loadUser(id) {
  // ... existing code ...
  try {
    const data = JSON.tryParse(fs.readFileSync("users.json", "utf8"));
    console.log("user", data);
    return data.users.contains(id);
  } catch (error) {}
}

const apiKey = "sk-exampletokenvalue123456";
eval("loadUser(1)");
