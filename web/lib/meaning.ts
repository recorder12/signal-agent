// What each page means, in plain words. `text` is always shown. `fits` opens, and says how the page belongs with the others.
export const MEANING = {
  papers: {
    text: "New technology often shows up in research before anyone sells it. This page counts every new paper on arXiv and shows which words appear in more papers than before. A rise means that more researchers work on something now, so it is an early sign and not a sign of sales.",
    fits: ["Layer 1 asks what is new. Papers show what researchers study, patents show what companies want to protect, filings show what they do, funding shows where investors put money, and hiring shows which skills are wanted.",
      "The other layers ask what happens next. Layer 2 looks at whether experts talk about it, Layer 3 at whether people start businesses, and Layer 4 at what runs short. One rise alone says little. The same subject in several places is worth a closer look."],
  },
  patents: {
    text: "Companies pay to protect the ideas that they hope to earn money with. This page counts US patent applications and shows which subjects and companies have more of them than before. Most are published about 18 months after the first filing, so you see what companies cared about then.",
    fits: ["Papers show what researchers study. Patents show what companies think they can sell. When a subject rises in both, an idea may be moving from research into business."],
  },
  filings: {
    text: "Companies with public shares must tell the SEC about important events, most of them within four business days. This page picks out the real ones, such as a merger, a large contract or a new factory. It shows what a company has done or signed, not only what it hopes for.",
    fits: ["Papers and patents show ideas. Filings show companies acting on them. They are also one of the three places where Layer 4 finds shortages, because companies say there what they cannot get."],
  },
  funding: {
    text: "Private companies tell the SEC when they raise money. This page lists the raises that stand out in their industry: very large, by a very young company, or where big raises are rare. Each one shows where investors are willing to put unusual money now.",
    fits: ["Money comes before hiring, machines and orders, so a raise can point to demand that comes later. A very young company with an unusual raise also counts for Layer 3 in the company search."],
  },
  hiring: {
    text: "Companies look for people before the work is done. This page shows for which jobs US employers want more people than before, and for which fewer. A rise means that a skill is in demand now. The numbers do not say why.",
    fits: ["Funding shows who has money to grow. Hiring shows which skills companies then look for. If a technology rises in papers and patents but nobody hires for it, it may still be far from daily use."],
  },
  spread: {
    text: "New ideas often move through small groups of experts before the public hears of them. This page counts how many different people in those groups talk about a topic each week. A slow rise in several groups means that interest is spreading. One loud week is often only advertising.",
    fits: ["Layer 1 shows that a technology exists. Layer 2 shows whether skilled people care about it. If they keep talking about it for weeks, companies, investors and new businesses may follow, and those appear in Layers 1 and 3."],
  },
  formation: {
    text: "When people see a chance to earn money, some of them start a business. This page counts applications for new businesses in each sector and compares them with the same months a year ago. A rise means that more people plan to start there. “Likely employers” are the ones that the Census expects to hire.",
    fits: ["Layers 1 and 2 follow single technologies. The sectors here are broad, so this layer shows where people in the whole country see room for a business. It is slower than the others, but it counts everyone, not only experts and large companies."],
  },
  bottlenecks: {
    text: "When demand grows faster than supply, something runs short. This page lists what buyers cannot get enough of now. A shortage often lets the makers raise their prices, and it gives others a reason to build more or to find a way around it.",
    fits: ["This is where the other layers meet daily business. A new technology needs parts, machines and power, and this layer shows which of them are missing. The startups and technologies that could ease a shortage come only from Layer 1.",
      "Shortages end. When enough new supply arrives, prices can fall again, so the direction matters as much as the shortage itself."],
  },
} as const;
