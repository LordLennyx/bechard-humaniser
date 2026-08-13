# -*- coding: utf-8 -*-
"""Write the AI half of the calibration corpus.

These are representative LLM outputs across the registers BH has to handle:
essay, blog, technical, business, academic, marketing, plus French.
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ai")
os.makedirs(OUT, exist_ok=True)

S = {}

S["essay_ai"] = """Artificial intelligence has fundamentally transformed the way we approach problem-solving in the modern era. As we navigate this rapidly evolving technological landscape, it is important to note that the implications extend far beyond mere automation. Organizations across diverse industries are increasingly recognizing the pivotal role that machine learning plays in driving operational efficiency.

Moreover, the integration of these sophisticated systems requires a comprehensive understanding of both technical and ethical considerations. Furthermore, stakeholders must carefully evaluate the potential risks associated with algorithmic decision-making. It is worth noting that transparency remains a crucial factor in building public trust.

In conclusion, while artificial intelligence offers unprecedented opportunities for innovation, it is essential that we approach its implementation with careful consideration. By fostering collaboration between technologists, policymakers, and the broader community, we can ensure that these powerful tools serve humanity's best interests."""

S["blog_ai"] = """In today's fast-paced digital world, building a personal brand has become more important than ever. Whether you are a seasoned professional or just starting your career journey, establishing a strong online presence can unlock countless opportunities.

First and foremost, it is crucial to identify your unique value proposition. What sets you apart from others in your field? Take time to reflect on your strengths, experiences, and passions. This foundational step will guide all your subsequent efforts.

Additionally, consistency is key when it comes to personal branding. Ensure that your messaging, visual identity, and tone remain aligned across all platforms. Moreover, engaging authentically with your audience fosters meaningful connections that can lead to valuable collaborations.

Ultimately, personal branding is not about self-promotion; it is about showcasing your authentic self while providing genuine value to your community. By embracing these strategies, you will be well-positioned to thrive in an increasingly competitive landscape."""

S["technical_ai"] = """Microservices architecture has emerged as a transformative approach to building scalable distributed systems. This architectural pattern decomposes monolithic applications into loosely coupled services, each responsible for a specific business capability.

One of the key advantages of this approach is that it enables independent deployment and scaling of individual components. Furthermore, teams can leverage different technology stacks for different services, optimizing each for its particular requirements. However, it is important to note that this flexibility comes with increased operational complexity.

Service discovery, load balancing, and distributed tracing become essential considerations. Additionally, developers must carefully design service boundaries to avoid creating a distributed monolith. Organizations should implement robust monitoring and observability practices to maintain system reliability.

In summary, microservices offer significant benefits for large-scale applications, but the decision to adopt this architecture should be made after careful evaluation of organizational readiness and technical requirements."""

S["business_ai"] = """The retail sector is undergoing a profound transformation driven by shifting consumer expectations and technological innovation. Companies that fail to adapt risk losing market share to more agile competitors.

Omnichannel strategies have become increasingly vital for retailers seeking to deliver seamless customer experiences. By integrating online and offline touchpoints, businesses can foster deeper customer relationships and drive incremental revenue growth. Moreover, data analytics enables organizations to personalize offerings at scale.

Supply chain resilience represents another critical consideration in the current environment. Recent disruptions have underscored the importance of diversified sourcing strategies. Furthermore, sustainability considerations are no longer optional; consumers increasingly expect brands to demonstrate genuine environmental commitment.

To remain competitive, retail leaders must embrace a holistic approach that balances operational efficiency with customer-centricity. Those who successfully navigate this complex landscape will be best positioned for long-term success."""

S["academic_ai"] = """Recent advances in natural language processing have significantly enhanced our ability to model complex linguistic phenomena. This paper examines the extent to which transformer-based architectures capture syntactic dependencies across diverse language families.

Our methodology employs a comprehensive evaluation framework encompassing twelve typologically distinct languages. It is important to note that previous studies have predominantly focused on Indo-European languages, thereby limiting the generalizability of their findings. Furthermore, we introduce a novel probing technique that isolates syntactic representations from lexical semantics.

The results demonstrate that model performance correlates strongly with the availability of training data, although morphologically rich languages exhibit consistently lower accuracy. Additionally, our analysis reveals that certain attention heads specialize in encoding grammatical relations.

These findings have important implications for the development of multilingual language technologies. Future research should explore whether targeted pretraining strategies can mitigate the observed performance disparities."""

S["marketing_ai"] = """Unlock the full potential of your business with our cutting-edge analytics platform. In an increasingly data-driven marketplace, organizations need robust tools that deliver actionable insights in real time.

Our comprehensive solution seamlessly integrates with your existing infrastructure, empowering teams to make informed decisions faster than ever before. Whether you are a growing startup or an established enterprise, our versatile platform scales to meet your evolving needs.

Key features include intuitive dashboards, customizable reporting, and advanced predictive modeling capabilities. Moreover, our dedicated support team ensures a smooth onboarding experience from day one. Furthermore, enterprise-grade security protocols safeguard your most sensitive information.

Join thousands of forward-thinking organizations that have transformed their operations with our innovative technology. Get started today and discover why industry leaders trust us to drive their digital transformation journey."""

S["history_ai"] = """The Industrial Revolution represents one of the most significant turning points in human history. Beginning in Britain during the late eighteenth century, this period of profound economic and social transformation reshaped societies across the globe.

Technological innovations played a crucial role in driving this transformation. The development of the steam engine, coupled with advances in textile manufacturing, fundamentally altered production processes. Moreover, improvements in transportation infrastructure facilitated the movement of goods and people on an unprecedented scale.

However, it is important to acknowledge that these advances came at considerable human cost. Working conditions in early factories were often hazardous, and urbanization created significant public health challenges. Furthermore, the environmental consequences of industrialization continue to reverberate today.

Ultimately, the Industrial Revolution laid the foundation for the modern world. Understanding this complex legacy remains essential for addressing contemporary challenges."""

S["health_ai"] = """Maintaining optimal cardiovascular health requires a multifaceted approach that encompasses diet, exercise, and lifestyle modifications. Research consistently demonstrates that small, sustainable changes yield significant long-term benefits.

Regular physical activity plays a pivotal role in supporting heart function. Health authorities recommend at least 150 minutes of moderate aerobic exercise weekly. Additionally, incorporating strength training twice per week can further enhance cardiovascular outcomes.

Nutritional considerations are equally important. A diet rich in whole grains, lean proteins, and diverse vegetables provides essential nutrients while limiting saturated fats. Moreover, reducing sodium intake can meaningfully impact blood pressure regulation.

It is worth noting that stress management and adequate sleep are frequently overlooked components of cardiovascular wellness. By embracing a holistic approach to health, individuals can significantly reduce their risk of developing chronic conditions."""

S["education_ai"] = """Digital learning platforms have fundamentally reshaped the educational landscape over the past decade. Institutions worldwide are increasingly adopting blended approaches that combine traditional instruction with online resources.

One of the most significant advantages of this shift is increased accessibility. Students in remote areas can now access high-quality educational content that was previously unavailable to them. Furthermore, adaptive learning technologies enable personalized instruction tailored to individual learning styles and paces.

However, it is important to note that this transition presents considerable challenges. The digital divide continues to disadvantage learners without reliable internet access. Additionally, educators require substantial professional development to effectively leverage these tools.

Ultimately, the successful integration of technology in education depends on thoughtful implementation that prioritizes pedagogical goals over technological novelty. By fostering collaboration between educators, technologists, and policymakers, we can build systems that genuinely enhance learning outcomes."""

S["fr_essai_ai"] = """L'intelligence artificielle transforme en profondeur notre rapport au travail. Dans un monde en constante evolution, il est important de noter que ces changements depassent largement la simple automatisation des taches repetitives.

De plus, l'integration de ces technologies necessite une comprehension approfondie des enjeux ethiques et sociaux. Par ailleurs, les acteurs economiques doivent evaluer avec soin les risques lies aux decisions algorithmiques. Il convient de souligner que la transparence joue un role crucial dans la construction de la confiance.

En outre, la formation des salaries constitue un element essentiel de cette transition. Les entreprises qui investissent dans le developpement des competences seront mieux positionnees pour tirer parti de ces outils innovants.

En conclusion, si l'intelligence artificielle offre des opportunites considerables, il est primordial d'aborder son deploiement avec discernement. En favorisant le dialogue entre les differentes parties prenantes, nous pourrons garantir que ces technologies servent l'interet general."""

S["fr_guide_ai"] = """De nos jours, la gestion du temps est devenue un enjeu majeur pour les professionnels. Que vous soyez cadre experimente ou jeune diplome, maitriser votre organisation personnelle peut transformer votre quotidien.

Tout d'abord, il est essentiel d'identifier vos priorites reelles. Quelles taches contribuent veritablement a vos objectifs ? Prenez le temps d'analyser votre emploi du temps actuel. Cette etape fondamentale guidera toutes vos demarches ulterieures.

Par ailleurs, la coherence est primordiale dans toute demarche d'organisation. Veillez a ce que vos methodes restent adaptees a votre rythme de travail. De plus, apprendre a deleguer favorise une repartition plus equilibree de la charge.

Finalement, une bonne gestion du temps ne consiste pas a travailler davantage, mais a travailler plus intelligemment. En adoptant ces approches, vous serez mieux arme pour relever les defis d'un environnement professionnel exigeant."""

for name, body in S.items():
    io.open(os.path.join(OUT, name + ".txt"), "w", encoding="utf-8").write(body.strip())

print("ai samples:", len(S), "| words:", sum(len(v.split()) for v in S.values()))
