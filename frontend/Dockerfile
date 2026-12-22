# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
ARG NODE_ALPINE_REF=node:alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33
FROM ${NODE_ALPINE_REF}

COPY . /app
WORKDIR /app
RUN yarn install --frozen-lockfile

USER 1000:1000
EXPOSE 3000
ENTRYPOINT ["yarn", "run", "start"]
