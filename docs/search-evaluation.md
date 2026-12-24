# Search evaluation

The events and queries are made up. 100 events, 50 queries, written before any search was run on them.

## Results

Run `python manage.py evaluate_search` to reproduce. Recall@5 is the share of the right events found in the first five results. nDCG@10 also rewards putting them higher (1.00 is perfect).

| Method | All 50: Recall@5 | All 50: nDCG@10 | Words (15): Recall@5 | Meaning (27): Recall@5 | Mixed (8): Recall@5 |
|---|---|---|---|---|---|
| substring (`GET /api/events?search=`) | 0.32 | 0.32 | 0.93 | 0.04 | 0.12 |
| keyword (PostgreSQL full text) | 0.61 | 0.56 | 0.97 | 0.33 | 0.88 |
| semantic (embeddings) | **0.95** | **0.92** | 1.00 | 0.93 | 0.94 |
| hybrid (both, merged) | 0.86 | 0.83 | 1.00 | 0.78 | 0.88 |

**Hybrid did not win.** It is far better than words alone, but worse than meaning alone. When a query shares no useful words with the right event, the word ranking still contributes matches on incidental words, and merging by position lets them push the right answer down.

The merge settings were not tuned afterwards: tuning on these 50 queries and then reporting them would overstate the result.

## Limits

- The data is made up, and the same author wrote the events and the queries.
- 27 of the 50 queries were written to share few words with their answers, which favours semantic search. Real users may type exact words more often.
- 100 events is small. Scores on a larger, real catalogue would differ.

## Labels to review

For each query, the events counted as right. To change one, edit `evaluation/queries.json` (ids are in `evaluation/events.json`).

1. **python** (words): Python Bootcamp; Advanced Python: asyncio in Practice
2. **jazz** (words): Jazz Night
3. **yoga** (words): Sunrise Yoga
4. **blood donation** (words): Blood Donation Camp
5. **cricket tournament** (words): Inter-College Cricket Tournament
6. **pottery** (words): Pottery Taster Session
7. **chess** (words): Chess Rapid Championship
8. **machine learning** (words): Intro to Machine Learning; Deep Learning with PyTorch
9. **Django** (words): Django REST API Masterclass
10. **marathon** (words): Half Marathon
11. **Pongal** (words): Pongal Celebration
12. **resume review** (words): Resume Review Drop-in
13. **Docker** (words): Docker and Kubernetes Day
14. **comedy** (words): Stand-up Comedy Show; Open Mic
15. **French** (words): French Conversation Table
16. **learn to code from scratch** (meaning): Python Bootcamp; JavaScript Fundamentals
17. **artificial intelligence** (meaning): Intro to Machine Learning; Deep Learning with PyTorch; LLM Application Night
18. **help me get hired** (meaning): Resume Review Drop-in; Mock Interview Saturday; Campus Placement Talk
19. **make software for phones** (meaning): Android App Development Lab
20. **cybersecurity competition** (meaning): Capture the Flag Night
21. **electronics for hobbyists** (meaning): Arduino and Sensors Workshop; Robotics Club Demo Day
22. **managing my money** (meaning): Personal Finance for Students; Stock Market Basics
23. **overcoming nervousness on stage** (meaning): Public Speaking Practice; Theatre Improvisation Lab
24. **live music performance** (meaning): Jazz Night; Carnatic Classical Concert; Indie Rock Gig
25. **learn an instrument** (meaning): Guitar for Absolute Beginners
26. **ballroom and partner dance** (meaning): Salsa Social
27. **baking at home** (meaning): Sourdough Bread Class; Cake Decorating Basics
28. **calm down and relieve stress** (meaning): Sunrise Yoga; Guided Meditation Evening; Mental Health Awareness Talk
29. **saving lives in an emergency** (meaning): First Aid and CPR Training; Blood Donation Camp
30. **go hiking** (meaning): Weekend Trek to Nandi Hills
31. **look at the night sky** (meaning): Stargazing Night
32. **protect the environment** (meaning): Beach Clean-up Drive; Tree Planting Sunday; Zero Waste Living Talk; Solar Power for Homes
33. **help homeless animals** (meaning): Animal Shelter Volunteer Day
34. **spend time with the elderly** (meaning): Old Age Home Visit
35. **volunteer to tutor kids** (meaning): Teach a Child to Read
36. **learn a foreign language** (meaning): Spoken Japanese Taster; French Conversation Table; German A1 Crash Course
37. **higher education overseas** (meaning): Study Abroad Fair; German A1 Crash Course
38. **art with a brush** (meaning): Watercolour Painting Morning
39. **reading and discussing novels** (meaning): Book Club: Science Fiction
40. **grow your own vegetables** (meaning): Gardening on Balconies
41. **things that break around the house** (meaning): Home Repair Basics
42. **history of the city** (meaning): Heritage Walk of George Town; Museum Night
43. **workshop in Chennai about cooking** (mixed): South Indian Breakfast Cooking
44. **online class for beginners to play guitar** (mixed): Guitar for Absolute Beginners
45. **Bengaluru coffee** (mixed): Coffee Tasting
46. **team video game contest** (mixed): E-sports Valorant Cup; Game Jam 48 Hours
47. **running event by the sea** (mixed): Half Marathon
48. **database query skills** (mixed): SQL for Analysts
49. **cloud computing talks** (mixed): AWS Community Meetup; Docker and Kubernetes Day
50. **meet investors for my startup** (mixed): Startup Pitch Evening
