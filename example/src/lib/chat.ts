import OpenAI from "openai";

const openai = new OpenAI();

export async function reply(prompt: string) {
  const r = await openai.chat.completions.create({
    model: "gpt-4o-mini",
    messages: [{ role: "user", content: prompt }],
  });
  return r.choices[0].message.content;
}
