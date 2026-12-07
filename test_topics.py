from cv_module.topics import get_topics, load_template

print(get_topics())

for name, topic_id in get_topics().items():
    t = load_template(topic_id)
    ratio = round(float((t > 127).sum()) / t.size, 3)
    print(topic_id, name, t.shape, ratio)

print(load_template(99))