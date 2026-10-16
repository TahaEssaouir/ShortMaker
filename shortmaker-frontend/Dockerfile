FROM node:20-alpine

WORKDIR /app

# Installation des dépendances
COPY package.json package-lock.json* ./
RUN npm install

# Copie du code source
COPY . .

EXPOSE 3000

# Lancement en mode développement pour une exécution locale simple
CMD ["npm", "run", "dev"]