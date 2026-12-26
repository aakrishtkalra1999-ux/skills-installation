# The method both co-founders follow

Built from the class method: the "Research co-founder" page, the Café Coffee Day discussion guide, and the two-co-founder brief.

## 1. From problem to question
- State the search problem as **one yes or no question** a manager could act on: "Should X do Y?"
- Write 2 to 4 **decision criteria**: what must all be true for a YES. Put numbers on them now, before seeing any data.
- Break it into 10 to 18 market research questions, at least two per stage: problem, size, current solutions, edge, profitability. Give each a hypothesis that could turn out wrong.

## 2. Secondary research: seven folders
Expert, content, case study, historical, narrative, discourse, social media and sentiment.

Everything goes in `1_secondary/insights.csv`, one row per insight:

| Column | Meaning |
| --- | --- |
| evidence | The number, or the exact words, from the source |
| insight | So what? What it means for the question. Not a repeat of the evidence |
| cb_variable | The consumer behaviour variable it speaks to (list below) |
| claim_type | fact, estimate, opinion or assumption. A fact needs a link |
| reliability | 5 company filing or official data, 4 major press, 3 trade press or named expert, 2 blog, 1 anonymous post |
| drawn_by | `human` or `ai` |

Where sources disagree, keep both rows and say so. Never average them.

**A good insight** has a tension in it. Weak: "Young people like cafés." Strong: "People pay ₹200 to sit for an hour, not for the coffee, so a café that hurries them out removes what they paid for."

## 3. Consumer behaviour variables
- **In the person:** motivation, needs, perception, learning and memory, attitudes, personality, self-image, lifestyle (activities, interests, opinions), involvement, perceived risk
- **Around the person:** culture, sub-culture, social class, family, reference groups, opinion leaders, life stage
- **The situation:** occasion, company, time, place, mood
- **The decision:** need recognition, search, evaluation, purchase, after purchase, habit, loyalty, switching

## 4. Discussion guide
- 80 to 90 open questions with probes. For a short session, star about 27 core ones.
- Order: warm-up, habits, projective exercises, direct questions on the brand, close. Hide the brand until the direct part.
- At least 6 projective exercises across association, completion, construction and expressive. Tag each with `[projective]`.
- No more than 15 direct questions in a row. Tiredness sets in around question 70, so plan a break.
- Each question tests a hypothesis or a consumer behaviour variable. Cut it if it does neither.
- Number questions `Q1`, `Q2` at the start of a line so the checker can count them.

## 5. Fieldwork and coding
- Interviews one to one. Focus groups of 7 to 12, each with one type of person.
- Code in three passes: label each idea, group the labels into themes, find the theme that ties them together.
- Every code carries an exact quote. `mr.py check` throws out quotes that are not in the transcript.
- **Saturated** when the last three inputs each add under 10% new codes.
- **A finding** needs two or more methods and two or more situations. Anything less is a lead.
- Watch for: social desirability, groupthink, nostalgia, leading questions, tiredness.

## 6. Survey
- At most 30 questions. Rating questions on a 5-point scale, at least 8 of them, two or more per construct.
- Statements come from people's own words in the codes.
- Target sample is 8 times the number of variables: 25 variables need 200 people.

## 7. Analysis, all done by `mr.py analyse`
Chi-square, then factor analysis (KMO, eigenvalue over 1, varimax), then logistic regression, then high/medium/low segments, then k-means clusters, then the target.

## 8. How sure the verdict may be

| Evidence | Label | Ceiling |
| --- | --- | --- |
| Synthetic, any size | SYNTHETIC HYPOTHESIS | 55 |
| Real survey below target sample | TENTATIVE | 75 |
| Real survey at target sample | CONFIRMED | 95 |

Code sets the label. The agents cannot raise it.
